"""Storage tests use temporary data; no campaign evidence is deleted or verified."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from inspecta_scp.config import PolicyError
from inspecta_scp.retention import GIB, Retention
from inspecta_scp.storage import Store


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = Store(self.root / "state")
        self.retention = Retention(self.store)
        self.now = 2000000000

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def run_record(self, state="CHECKED", days_old=100, result=None):
        key = self.store.create({"config": {"budget": {"wall_seconds": 600, "aggregate_model_tokens": 100}}, "config_sha256": "synthetic"})
        self.store.db.execute("UPDATE runs SET state=?,created=?,result=? WHERE id=?",
                              (state, self.now - days_old * 86400, json.dumps(result) if result else None, key))
        self.store.db.execute("UPDATE events SET timestamp=? WHERE run_id=?", (self.now - days_old * 86400, key))
        folder = self.store.root / "runs" / key
        (folder / "stdout.log").write_bytes(b"synthetic evidence\n" * 200)
        return key

    def rows(self):
        return {r["run_id"]: r for r in self.retention.dashboard(now=self.now)["runs"]}

    def test_policy_round_trip_stale_save_and_noop(self):
        key = self.run_record()
        first = self.retention.save(key, {"mode": "days", "days": 7}, "builtin")
        self.assertNotEqual(first["revision"], "builtin")
        self.assertEqual(Retention(self.store).policy(key)["policy"], {"mode": "days", "days": 7})
        same = self.retention.save(key, first["policy"], first["revision"])
        self.assertEqual(same["revision"], first["revision"])
        with self.assertRaisesRegex(PolicyError, "another client"):
            self.retention.save(key, {"mode": "keep"}, "builtin")
        for value in ({"mode": "days", "days": True}, {"mode": "days", "days": 365},
                      {"mode": "date", "until": "2026-02-30"}, {"mode": "delete"},
                      {"mode": "keep", "delete": True}):
            with self.subTest(policy=value), self.assertRaises(PolicyError):
                self.retention.save(key, value, first["revision"])

    def test_defaults_keep_and_inclusive_utc_date(self):
        recent = self.run_record(days_old=20)
        failure = self.run_record(state="FAILED", days_old=20)
        kept = self.run_record()
        self.retention.save(kept, {"mode": "keep"}, "builtin")
        rows = self.rows()
        self.assertFalse(rows[recent]["eligible"])
        self.assertTrue(rows[failure]["eligible"])
        self.assertIn("Keep is selected", rows[kept]["protection_reasons"])
        saved = self.retention.save(recent, {"mode": "date", "until": "2026-09-28"}, "builtin")
        result = self.retention.dashboard(now=1790639999)
        dated = next(r for r in result["runs"] if r["run_id"] == recent)
        self.assertEqual(dated["expires_at"], "2026-09-29T00:00:00+00:00")
        self.assertEqual(saved["policy"]["until"], "2026-09-28")

    def test_active_unknown_usage_and_pending_approval_are_protected(self):
        active = self.run_record(state="PAUSED")
        unknown = self.run_record()
        pending = self.run_record()
        self.store.db.execute("UPDATE runs SET usage_unknown=1 WHERE id=?", (unknown,))
        self.store.record("approval", {"subject": {"run_id": pending}, "action": "approve_dataset"})
        for row in self.rows().values():
            self.assertFalse(row["eligible"])
            self.assertTrue(row["protection_reasons"])
        self.assertEqual({active, unknown, pending}, set(self.rows()))

    def test_qualification_transitive_dependency_and_pinned_draft(self):
        proof = self.run_record()
        draft = self.run_record()
        free = self.run_record()
        evidence = self.store.record("synthetic_evidence", {"run_id": proof})
        self.store.record("qualification", {"dependency_records": [{"kind": "synthetic_evidence", "id": evidence["id"]}]})
        self.store.record("candidate_rule", {"record": {"evidence_run": draft}})
        rows = self.rows()
        self.assertFalse(rows[proof]["eligible"])
        self.assertFalse(rows[draft]["eligible"])
        self.assertTrue(rows[free]["eligible"])
        # Invalid qualification dependencies prevent reclamation instead of being skipped.
        (self.store.root / "objects" / (evidence["id"] + ".json")).write_text("{}")
        snapshot = self.retention.dashboard(now=self.now)
        self.assertTrue(snapshot["dependency_review_errors"])
        self.assertFalse(any(r["eligible"] for r in snapshot["runs"]))

    def test_shared_run_and_hardlink_dependencies_not_reclaimed(self):
        shared = self.run_record()
        owner = self.run_record(result={"source_run_id": shared})
        standalone = self.run_record()
        target = self.store.root / "runs" / standalone / "stdout.log"
        os.link(target, self.root / "shared-external.log")
        rows = self.rows()
        self.assertFalse(rows[shared]["eligible"])
        self.assertTrue(rows[owner]["eligible"])
        self.assertTrue(rows[standalone]["eligible"])
        self.assertEqual(rows[standalone]["detail_bytes"], 0)
        self.assertEqual(rows[standalone]["measurement"]["shared_files"], 1)

    def test_shared_record_dependency_and_recent_activity(self):
        shared = self.run_record()
        evidence = self.store.record("synthetic_report", {"source_run_id": shared})
        self.run_record(result={"report_record_id": evidence["id"]})
        recent = self.run_record()
        self.store.event(recent, "synthetic_recent_check", {})
        self.store.db.execute("UPDATE events SET timestamp=? WHERE run_id=? AND kind='synthetic_recent_check'", (self.now - 86400, recent))
        rows = self.rows()
        self.assertFalse(rows[shared]["eligible"])
        self.assertFalse(rows[recent]["expired"])

    def test_missing_qualification_dependency_preserves_all_details(self):
        key = self.run_record()
        self.store.record("qualification", {"dependency_records": [{"kind": "report", "id": "a" * 64}]})
        row = self.rows()[key]
        self.assertFalse(row["eligible"])
        self.assertIn("Dependency review incomplete; preserve until reviewed", row["protection_reasons"])

    def test_symlink_external_tree_is_not_followed(self):
        key = self.run_record()
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "large.log").write_bytes(b"x" * 100000)
        (self.store.root / "runs" / key / "link").symlink_to(outside, target_is_directory=True)
        row = self.rows()[key]
        self.assertFalse(row["eligible"])
        self.assertEqual(row["measurement"]["symlinks_skipped"], 1)
        self.assertLess(row["measurement"]["logical_bytes"], 100000)

    def test_inventory_and_dependency_limits_fail_closed(self):
        key = self.run_record()
        result = Retention(self.store, max_entries=1).dashboard(now=self.now)
        self.assertFalse(result["runs"][0]["eligible"])
        self.assertFalse(result["preview"]["complete"])
        self.store.record("qualification", {"dependency_run_ids": [key]})
        result = Retention(self.store, max_dependency_bytes=1).dashboard(now=self.now)
        self.assertFalse(result["runs"][0]["eligible"])
        self.assertIn("Dependency review incomplete; preserve until reviewed", result["runs"][0]["protection_reasons"])

    def test_durable_jobs_and_unsettled_calls_are_protected(self):
        key = self.run_record()
        self.store.db.execute("CREATE TABLE work_jobs (spec TEXT, state TEXT)")
        self.store.db.execute("INSERT INTO work_jobs VALUES(?, 'INTERRUPTED')", (json.dumps({"bindings": {"run_id": key}}),))
        self.assertFalse(self.rows()[key]["eligible"])
        other = self.run_record()
        self.store.db.execute("INSERT INTO campaign_calls VALUES('call', 'campaign', 1, 0)")
        self.assertFalse(self.rows()[other]["eligible"])

    def test_preview_is_read_only_and_preserves_summary_records(self):
        key = self.run_record()
        folder = self.store.root / "runs" / key
        (folder / "summary.json").write_text('{"status":"synthetic"}')
        (folder / "input-workspace-manifest.json").write_text('{"files":{}}')
        obj = self.store.object({"test": "retained object"})
        before = {str(p): p.read_bytes() for p in self.store.root.rglob("*") if p.is_file() and p.suffix not in {"-wal", "-shm"} and "sqlite3" not in p.name}
        changes = self.store.db.total_changes
        preview = self.retention.preview([key], now=self.now)
        self.assertGreater(preview["reclaimable_bytes"], 0)
        self.assertEqual(preview["eligible_run_ids"], [key])
        self.assertFalse(any(p["path"].endswith("summary.json") for p in preview["file_samples"]))
        self.assertFalse(any(p["path"].endswith("input-workspace-manifest.json") for p in preview["file_samples"]))
        self.assertEqual(self.store.db.total_changes, changes)
        self.assertEqual(before, {str(p): p.read_bytes() for p in self.store.root.rglob("*") if p.is_file() and "sqlite3" not in p.name})
        self.assertEqual(self.store.load_object(obj), {"test": "retained object"})
        with self.assertRaises(PolicyError):
            self.retention.preview(["unknown"], now=self.now)

    def test_actual_partition_and_working_space_warnings(self):
        real = self.retention.partition()
        self.assertEqual(real["free_bytes"], shutil.disk_usage(self.store.root).free)
        self.assertEqual(real["device"], self.store.root.stat().st_dev)
        usage = type(shutil.disk_usage(self.store.root))(100 * GIB, 96 * GIB, 4 * GIB)
        with patch("inspecta_scp.retention.shutil.disk_usage", return_value=usage):
            result = self.retention.working_space(5 * GIB)
            self.assertEqual(result["partition"]["severity"], "critical")
            self.assertFalse(result["can_fit"])
        with self.assertRaises(PolicyError):
            self.retention.working_space(True)
        self.assertIsNone(self.retention.dashboard(now=self.now)["last_verified_backup"])

    def test_cache_age_cap_shared_and_dependency_preview_without_deletion(self):
        cache = self.store.root / "cache"
        cache.mkdir()
        for name in ("old.bin", "recent.bin", "shared.bin", "qualified.bin"):
            (cache / name).write_bytes(b"x" * 100)
            os.utime(cache / name, (self.now - 8 * 86400, self.now - 8 * 86400))
        os.utime(cache / "recent.bin", (self.now, self.now))
        os.link(cache / "shared.bin", self.root / "kept-link.bin")
        self.store.record("qualification", {"artifact_dependencies": [{"path": str(cache / "qualified.bin"), "sha256": "synthetic"}]})
        with patch.dict("inspecta_scp.retention.DEFAULTS", {"provisional_cache_cap_bytes": 1}):
            preview = self.retention.dashboard(now=self.now)["cache_preview"]
        self.assertEqual(preview["age_candidate_count"], 3)
        self.assertEqual(preview["unprotected_age_candidate_count"], 1)
        self.assertEqual(preview["protected_age_candidate_count"], 2)
        self.assertTrue(preview["over_cap"])
        self.assertFalse(preview["scheduled"])
        self.assertEqual(len(list(cache.iterdir())), 4)
        self.assertTrue(preview["candidate_samples"][0]["path"].endswith("old.bin"))

    def test_active_run_blocks_shared_cache_preview(self):
        self.run_record(state="PAUSED")
        cache = self.store.root / "cache"
        cache.mkdir()
        (cache / "old.bin").write_text("old cache")
        os.utime(cache / "old.bin", (self.now - 8 * 86400, self.now - 8 * 86400))
        preview = self.retention.dashboard(now=self.now)["cache_preview"]
        self.assertEqual(preview["age_candidate_count"], 1)
        self.assertEqual(preview["unprotected_age_candidate_count"], 0)
        self.assertTrue(preview["blocking_reasons"])

    def test_latest_three_declared_release_family_pin_and_dependency(self):
        releases = []
        for index in range(5):
            approval = "synthetic-approval-" + str(index)
            self.store.db.execute("INSERT INTO decisions VALUES(?, 'APPROVED', 'Synthetic', ?)", (approval, self.now + index))
            releases.append(self.store.record("scoped_release", {"family": "synthetic-book", "revision": index, "approval_id": approval}))
        self.store.record("retention_pin", {"release_id": releases[0]["id"], "pinned": True})
        self.run_record(result={"rule_release": releases[1]["id"]})
        unclassified = self.store.record("release", {"approval_id": "synthetic-approval-0", "rules": []})
        preview = self.retention.dashboard(now=self.now)["release_retention_preview"]
        rows = {r["release_id"]: r for r in preview["items"]}
        self.assertTrue(preview["complete"])
        self.assertEqual(sum(r["outside_latest_three"] for r in rows.values()), 2)
        self.assertIn("Explicit release pin", rows[releases[0]["id"]]["protection_reasons"])
        self.assertIn("Referenced by a retained run, qualification or release", rows[releases[1]["id"]]["protection_reasons"])
        self.assertIsNone(rows[unclassified["id"]]["family_rank"])
        self.assertTrue(all(r["retained"] and not r["scheduled_for_removal"] for r in rows.values()))


if __name__ == "__main__":
    unittest.main()
