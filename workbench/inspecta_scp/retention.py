"""Bounded storage observations and reversible retention preferences.

This module deliberately has no deletion, compaction, upload or archive operation.
An expired preference only makes unprotected run details eligible for a preview.
The database, rulebooks, decisions, summaries and content-addressed objects stay.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import shutil
import stat
import time

from .config import PolicyError
from .storage import safe_child

GIB = 1024 ** 3
TERMINAL = {"CHECKED", "BLOCKED", "FAILED", "CANCELLED", "BUDGET_EXHAUSTED"}
ROOT_KINDS = {"candidate_rule", "rule_review", "lesson", "curated_lesson", "release",
              "release_draft", "scoped_release", "scoped_release_draft", "scoped_rulebook", "scoped_rulebook_batch", "retention_pin"}
PRESERVED_NAMES = {"resolved-config.json", "result.json", "input-manifest.json", "input-workspace-manifest.json", "summary.json"}
DEFAULTS = {"ordinary_days": 30, "failed_days": 14, "inactive_cache_days": 7,
            "provisional_cache_cap_bytes": 10 * GIB, "latest_approved_releases_per_family": 3,
            "automatic_cleanup": False,
            "release_protection": "All recorded releases and rulebook dependencies are protected in this preview; latest-three pruning is not enabled."}


def validate_policy(policy):
    if not isinstance(policy, dict):
        raise PolicyError("Retention policy must be an object")
    mode = policy.get("mode")
    expected = {"mode", "days"} if mode == "days" else {"mode", "until"} if mode == "date" else {"mode"}
    if mode not in {"default", "days", "date", "keep"} or set(policy) != expected:
        raise PolicyError("Choose workspace default, 7/30/90 days, a date, or Keep")
    if mode == "days" and (type(policy["days"]) is not int or policy["days"] not in {7, 30, 90}):
        raise PolicyError("Retention days must be 7, 30 or 90")
    if mode == "date":
        value = policy["until"]
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise PolicyError("Retention date must be YYYY-MM-DD")
        try:
            if date.fromisoformat(value) == date.max:
                raise ValueError("Retention must have a representable following day")
        except ValueError as exc:
            raise PolicyError("Retention date must be a real calendar date") from exc
    return dict(policy)


def _iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


class Retention:
    def __init__(self, store, *, max_entries=20000, max_seconds=2.0, max_dependency_seconds=3.0, max_dependency_bytes=32 * 1024 ** 2):
        self.store = store
        self.max_entries = max_entries
        self.max_seconds = max_seconds
        self.max_dependency_seconds = max_dependency_seconds
        self.max_dependency_bytes = max_dependency_bytes

    def policy(self, run_id):
        self.store.get(run_id)
        return self._policies({run_id})[run_id]

    def _policies(self, run_ids):
        result = {}
        # Preferences are append-only, content-addressed revisions; rowid orders saves.
        for row in self.store.db.execute("SELECT id FROM records WHERE kind='run_retention' ORDER BY rowid DESC"):
            value = self.store.read_record("run_retention", row[0])
            run_id = value["run_id"]
            if run_id in run_ids and run_id not in result:
                result[run_id] = {"revision": value["id"], "policy": validate_policy(value["policy"]),
                                  "saved_at": value["saved_at"]}
                if len(result) == len(run_ids):
                    break
        return {run_id: result.get(run_id, {"revision": "builtin", "policy": {"mode": "default"}, "saved_at": None}) for run_id in run_ids}

    def save(self, run_id, policy, expected_revision):
        value = validate_policy(policy)
        self.store.db.execute("BEGIN IMMEDIATE")
        try:
            current = self.policy(run_id)
            if current["revision"] != expected_revision:
                raise PolicyError("Retention changed in another client. Reload before saving.")
            if current["policy"] != value:
                self.store.record("run_retention", {"run_id": run_id, "policy": value,
                                  "previous_revision": expected_revision, "saved_at": _iso(time.time())})
            result = {"run_id": run_id, **self.policy(run_id), "preview_only": True,
                      "notice": "Preference saved. No history, evidence or files were removed."}
            self.store.db.execute("COMMIT")
            return result
        except BaseException:
            self.store.db.execute("ROLLBACK")
            raise

    def partition(self):
        root = self.store.root
        usage = shutil.disk_usage(root)
        device = root.stat().st_dev
        mount = root
        while mount.parent != mount and mount.parent.stat().st_dev == device:
            mount = mount.parent
        percent = 100 * usage.used / usage.total if usage.total else 0
        severity = "critical" if usage.free < 10 * GIB or percent > 95 else "warning" if usage.free < 20 * GIB or percent > 85 else "ok"
        warnings = [] if severity == "ok" else [
            "Free space is below 10 GiB or usage exceeds 95%." if severity == "critical" else
            "Free space is below 20 GiB or usage exceeds 85%."]
        return {"path": str(mount), "measured_path": str(root), "device": device,
                "total_bytes": usage.total, "used_bytes": usage.used, "free_bytes": usage.free,
                "used_percent": round(percent, 2), "severity": severity, "warnings": warnings}

    def working_space(self, required_bytes):
        if type(required_bytes) is not int or required_bytes < 0 or required_bytes > 9007199254740991:
            raise PolicyError("Expected working space must be a nonnegative safe integer")
        partition = self.partition()
        available = partition["free_bytes"]
        return {"required_bytes": required_bytes, "partition": partition,
                "can_fit": required_bytes <= available,
                "remaining_after_bytes": max(0, available - required_bytes),
                "warning": "Estimated job space would leave less than 10 GiB free." if available - required_bytes < 10 * GIB else None,
                "notice": "Point-in-time estimate, not a space reservation or authorization to start a job."}

    def _scan(self, path, budget, *, run_details=False, cache_cutoff=None):
        result = {"path": str(path), "present": path.exists() or path.is_symlink(),
                  "logical_bytes": 0, "allocated_bytes": 0, "detail_bytes": 0, "files": 0,
                  "complete": True, "errors": [], "shared_files": 0, "symlinks_skipped": 0,
                  "sample_files": [], "cache_items": []}
        if not result["present"]:
            return result
        todo = [path]
        device = self.store.root.stat().st_dev
        while todo:
            if budget["entries"] >= self.max_entries or time.monotonic() >= budget["deadline"]:
                result["complete"] = False
                result["errors"].append("Measurement bound reached; bytes are a lower bound.")
                break
            current = todo.pop()
            budget["entries"] += 1
            try:
                info = current.lstat()
                if stat.S_ISLNK(info.st_mode):
                    result["symlinks_skipped"] += 1
                    continue
                if info.st_dev != device:
                    result["complete"] = False
                    result["errors"].append("Different partition skipped: " + str(current))
                    continue
                if stat.S_ISDIR(info.st_mode):
                    # scandir is consumed incrementally, so a huge directory cannot create an unbounded list.
                    with os.scandir(current) as entries:
                        for entry in entries:
                            if len(todo) + budget["entries"] >= self.max_entries:
                                result["complete"] = False
                                result["errors"].append("Directory entry bound reached; bytes are a lower bound.")
                                break
                            todo.append(Path(entry.path))
                    continue
                if not stat.S_ISREG(info.st_mode):
                    result["complete"] = False
                    result["errors"].append("Nonregular entry skipped: " + str(current))
                    continue
                allocated = getattr(info, "st_blocks", (info.st_size + 511) // 512) * 512
                result["files"] += 1
                result["logical_bytes"] += info.st_size
                result["allocated_bytes"] += allocated
                shared = info.st_nlink > 1
                if shared:
                    result["shared_files"] += 1
                if cache_cutoff is not None and info.st_mtime < cache_cutoff:
                    result["cache_items"].append({"path": str(current.relative_to(self.store.root)),
                         "allocated_bytes": allocated, "logical_bytes": info.st_size,
                         "modified_at": _iso(info.st_mtime), "shared": shared})
                preserved = run_details and current.parent == path and current.name in PRESERVED_NAMES
                if run_details and not shared and not preserved:
                    result["detail_bytes"] += allocated
                    if len(result["sample_files"]) < 100:
                        result["sample_files"].append({"path": str(current.relative_to(self.store.root)), "allocated_bytes": allocated})
            except OSError as exc:
                result["complete"] = False
                if len(result["errors"]) < 10:
                    result["errors"].append(str(exc))
        return result

    def _protections(self, runs, policies):
        reasons = {r["id"]: set() for r in runs}
        ids = set(reasons)
        record_rows = self.store.db.execute("SELECT kind,id FROM records").fetchall()
        records = {row["id"]: row["kind"] for row in record_rows}
        loaded = {}
        spent = 0
        errors = []
        cache_refs = set()
        deadline = time.monotonic() + self.max_dependency_seconds

        def load(key):
            nonlocal spent
            if key in loaded:
                return loaded[key]
            if time.monotonic() >= deadline:
                raise PolicyError("Dependency review time bound reached")
            path = safe_child(self.store.root, "objects/" + key + ".json")
            spent += path.stat().st_size
            if spent > self.max_dependency_bytes:
                raise PolicyError("Dependency review byte bound reached")
            loaded[key] = self.store.read_record(records[key], key)
            for dependency in loaded[key].get("dependency_records", []):
                if not isinstance(dependency, dict) or dependency.get("id") not in records:
                    raise PolicyError("A retained qualification record dependency is missing")
            for run_id in loaded[key].get("dependency_run_ids", []):
                if run_id not in ids:
                    raise PolicyError("A retained qualification run dependency is missing")
            return loaded[key]

        def refs(value):
            found_runs, found_records = set(), set()
            todo = [value]
            while todo:
                value = todo.pop()
                if isinstance(value, dict):
                    todo.extend(value.values())
                elif isinstance(value, list):
                    todo.extend(value)
                elif isinstance(value, str):
                    if value in records:
                        found_records.add(value)
                    if value in ids:
                        found_runs.add(value)
                    # Also recognize exact run folder references inside artifact paths.
                    match = re.search(r"(?:^|/)runs/([0-9a-f]{32})(?:/|$)", value)
                    if match and match[1] in ids:
                        found_runs.add(match[1])
                    cache_root = str(self.store.root / "cache")
                    if value == cache_root or value.startswith(cache_root + "/"):
                        cache_refs.add(str(safe_child(self.store.root, value[len(str(self.store.root)) + 1:])))
                    elif value == "cache" or value.startswith("cache/"):
                        cache_refs.add(str(safe_child(self.store.root, value)))
            return found_runs, found_records

        def protect(value, reason):
            queue = [value]
            seen = set()
            while queue:
                target_runs, target_records = refs(queue.pop())
                for run_id in target_runs:
                    reasons[run_id].add(reason)
                for key in target_records - seen:
                    seen.add(key)
                    queue.append(load(key))

        try:
            decisions = {r["request_id"]: r["decision"] for r in self.store.db.execute("SELECT * FROM decisions")}
            for row in record_rows:
                kind, key = row["kind"], row["id"]
                if kind in ROOT_KINDS or "qualification" in kind or "attestation" in kind or "release" in kind:
                    protect(load(key), "Retained rulebook, qualification, pin or curated lesson dependency")
                elif kind == "approval" and decisions.get(key) not in {"REJECTED", "REVOKED"}:
                    protect(load(key), "Pending or approved decision dependency")
            for run in runs:
                if run["state"] not in TERMINAL:
                    reasons[run["id"]].add("Run is active or resumable")
                if run["worker"] or run["reserved_tokens"] or run["usage_unknown"]:
                    reasons[run["id"]].add("Worker or model usage needs reconciliation")
                if policies[run["id"]]["policy"]["mode"] == "keep":
                    reasons[run["id"]].add("Keep is selected")
            for row in self.store.db.execute("SELECT run_id FROM reservations WHERE settled=0"):
                if row[0] in reasons:
                    reasons[row[0]].add("Unsettled run reservation")
            if self.store.db.execute("SELECT 1 FROM campaign_calls WHERE settled=0 LIMIT 1").fetchone():
                for values in reasons.values():
                    values.add("Unsettled campaign call; ownership reconciliation required")
            if self.store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='work_jobs'").fetchone():
                for row in self.store.db.execute("SELECT spec FROM work_jobs WHERE state IN ('QUEUED','RUNNING','INTERRUPTED')"):
                    protect(json.loads(row[0]), "Queued, active or interrupted job dependency")
            # Shared dependencies remain protected even when the referring run's preference expires.
            for run in runs:
                for raw in (run["config"], run["result"]):
                    if raw:
                        direct, linked = refs(json.loads(raw))
                        for target in direct - {run["id"]}:
                            reasons[target].add("Shared dependency referenced by another retained run")
                        for key in linked:
                            protect(load(key), "Dependency referenced by retained run evidence")
        except (OSError, ValueError, KeyError, TypeError, PolicyError) as exc:
            errors.append(str(exc))
            for values in reasons.values():
                values.add("Dependency review incomplete; preserve until reviewed")
        return reasons, errors, cache_refs

    def _cache_preview(self, measurement, rows, dependency_errors, cache_refs):
        reasons = []
        if dependency_errors:
            reasons.append("Dependency review incomplete")
        if not measurement["complete"]:
            reasons.append("Cache inventory incomplete")
        if any(r["state"] not in TERMINAL or r["worker"] or r["reserved_tokens"] or r["usage_unknown"] for r in rows):
            reasons.append("Active/resumable run or unsettled usage may need shared caches")
        if self.store.db.execute("SELECT 1 FROM campaign_calls WHERE settled=0 LIMIT 1").fetchone():
            reasons.append("Unsettled campaign call")
        if self.store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='work_jobs'").fetchone():
            if self.store.db.execute("SELECT 1 FROM work_jobs WHERE state IN ('QUEUED','RUNNING','INTERRUPTED') LIMIT 1").fetchone():
                reasons.append("Queued, active or interrupted job may need shared caches")
        aged = measurement.get("cache_items", [])
        candidates = []
        protected = 0
        for item in aged:
            path = str(self.store.root / item["path"])
            shared = item["shared"] or any(path == ref or path.startswith(ref.rstrip("/") + "/") for ref in cache_refs)
            if shared or reasons:
                protected += 1
            else:
                candidates.append(item)
        cap = DEFAULTS["provisional_cache_cap_bytes"]
        return {"preview_only": True, "scheduled": False, "inactive_days": DEFAULTS["inactive_cache_days"],
                "provisional_cap_bytes": cap, "measured_allocated_bytes": measurement["allocated_bytes"],
                "over_cap": measurement["allocated_bytes"] > cap if measurement["complete"] or measurement["allocated_bytes"] > cap else None,
                "bytes_above_cap_lower_bound": max(0, measurement["allocated_bytes"] - cap),
                "age_candidate_count": len(aged), "age_candidate_bytes": sum(i["allocated_bytes"] for i in aged),
                "unprotected_age_candidate_count": len(candidates), "unprotected_age_candidate_bytes": sum(i["allocated_bytes"] for i in candidates),
                "protected_age_candidate_count": protected, "candidate_samples": candidates[:100],
                "complete": measurement["complete"] and not dependency_errors, "blocking_reasons": reasons,
                "notice": "Modification age is an inactivity heuristic, not proof that a cache is disposable. All cache files remain; no cleanup is scheduled. The provisional cap never overrides dependencies or pins."}

    def _release_preview(self, rows):
        """Rank explicit release families without inventing missing lineage."""
        releases = self.store.db.execute("SELECT rowid,kind,id FROM records WHERE kind IN ('release','scoped_release') ORDER BY rowid DESC LIMIT 1001").fetchall()
        complete = len(releases) <= 1000
        releases = releases[:1000]
        items, errors = [], []
        release_ids = {r["id"] for r in releases}
        pinned, dependencies = set(), set()
        deadline = time.monotonic() + self.max_dependency_seconds
        spent = 0

        def read(kind, key):
            nonlocal spent
            spent += safe_child(self.store.root, "objects/" + key + ".json").stat().st_size
            if spent > self.max_dependency_bytes or time.monotonic() >= deadline:
                raise PolicyError("Release inventory bound reached")
            return self.store.read_record(kind, key)

        def references(value):
            found, todo = set(), [value]
            while todo:
                part = todo.pop()
                if isinstance(part, dict):
                    todo.extend(part.values())
                elif isinstance(part, list):
                    todo.extend(part)
                elif isinstance(part, str) and part in release_ids:
                    found.add(part)
            return found

        try:
            pin_seen = set()
            for row in self.store.db.execute("SELECT id FROM records WHERE kind='retention_pin' ORDER BY rowid DESC"):
                value = read("retention_pin", row[0])
                referenced = references(value) - pin_seen
                pin_seen |= referenced
                if value.get("pinned", True):
                    pinned |= referenced
            for run in rows:
                for raw in (run["config"], run["result"]):
                    if raw:
                        dependencies |= references(json.loads(raw))
            for row in self.store.db.execute("SELECT kind,id FROM records WHERE kind LIKE '%qualification%' OR kind LIKE '%attestation%'"):
                dependencies |= references(read(row["kind"], row["id"]))
            counts = {}
            for row in releases:
                value = read(row["kind"], row["id"])
                dependencies |= references({k: v for k, v in value.items() if k != "id"})
                family = value.get("family") or value.get("rulebook_family")
                if not isinstance(family, str) or not family.strip():
                    family = None
                approval = self.store.db.execute("SELECT decision,decided FROM decisions WHERE request_id=?", (value.get("approval_id"),)).fetchone()
                approved = bool(approval and approval["decision"] == "APPROVED")
                rank = None
                if approved and family:
                    counts[family] = counts.get(family, 0) + 1
                    rank = counts[family]
                items.append({"release_id": row["id"], "kind": row["kind"], "family": family,
                              "approved": approved, "approval_decided_at": _iso(approval["decided"]) if approval else None,
                              "family_rank": rank, "retained": True, "scheduled_for_removal": False,
                              "outside_latest_three": rank is not None and rank > DEFAULTS["latest_approved_releases_per_family"],
                              "protection_reasons": ["Inventory incomplete; preserve until reviewed"]})
            for item in items:
                reasons = []
                if item["family"] is None:
                    reasons.append("Release family is not declared; lineage must be reviewed before pruning")
                if not item["approved"]:
                    reasons.append("Current publication approval is absent or revoked; preserve for audit")
                if item["family_rank"] is not None and item["family_rank"] <= DEFAULTS["latest_approved_releases_per_family"]:
                    reasons.append("Within latest three approved releases of the declared family")
                if item["release_id"] in pinned:
                    reasons.append("Explicit release pin")
                if item["release_id"] in dependencies:
                    reasons.append("Referenced by a retained run, qualification or release")
                item["outside_latest_three"] = item["family_rank"] is not None and item["family_rank"] > DEFAULTS["latest_approved_releases_per_family"]
                item["protection_reasons"] = reasons or ["Older release remains protected; a separate cleanup review is required"]
        except (OSError, ValueError, KeyError, TypeError, PolicyError) as exc:
            errors.append(str(exc))
            complete = False
        return {"preview_only": True, "scheduled": False, "latest_approved_per_family": DEFAULTS["latest_approved_releases_per_family"],
                "complete": complete, "errors": errors, "items": items,
                "notice": "All releases and their evidence remain. Ranking uses immutable publication insertion order within explicitly declared families. Missing-family releases are unclassified and protected; cache/age policies never remove a retained qualification dependency."}

    def _snapshot(self, now=None):
        now = time.time() if now is None else now
        rows = [dict(row) for row in self.store.db.execute("SELECT * FROM runs ORDER BY created DESC")]
        policies = self._policies({row["id"] for row in rows})
        protected, errors, cache_refs = self._protections(rows, policies)
        budget = {"entries": 0, "deadline": time.monotonic() + self.max_seconds}
        runs = []
        for row in rows:
            run_id = row["id"]
            policy = policies[run_id]["policy"]
            latest = self.store.db.execute("SELECT MAX(timestamp) FROM events WHERE run_id=?", (run_id,)).fetchone()[0]
            activity = max(row["created"], latest or row["created"])
            days = policy.get("days", DEFAULTS["failed_days"] if row["state"] in {"FAILED", "BLOCKED"} else DEFAULTS["ordinary_days"])
            expiry = None if policy["mode"] == "keep" else activity + days * 86400
            if policy["mode"] == "date":
                expiry = datetime.combine(date.fromisoformat(policy["until"]) + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc).timestamp()
            try:
                measure = self._scan(safe_child(self.store.root, "runs/" + run_id), budget, run_details=True)
            except PolicyError as exc:
                measure = {"logical_bytes": 0, "allocated_bytes": 0, "detail_bytes": 0, "files": 0,
                           "complete": False, "errors": [str(exc)], "symlinks_skipped": 1,
                           "shared_files": 0, "sample_files": []}
            reasons = sorted(protected[run_id])
            if not measure["complete"]:
                reasons.append("Detail inventory incomplete")
            if measure["symlinks_skipped"]:
                reasons.append("Symlink present; external targets were not followed")
            expired = expiry is not None and now >= expiry
            runs.append({"run_id": run_id, "state": row["state"], **policies[run_id],
                         "created_at": _iso(row["created"]), "last_activity_at": _iso(activity),
                         "expires_at": _iso(expiry) if expiry is not None else None,
                         "expired": expired, "eligible": expired and not reasons,
                         "protection_reasons": reasons, "detail_bytes": measure["detail_bytes"],
                         "measurement_complete": measure["complete"], "measurement": measure})
        categories = []
        for name, folder in (("evidence", "objects"), ("models", "models"), ("cache", "cache"), ("archives", "archives")):
            categories.append({"name": name, **self._scan(self.store.root / folder, budget, cache_cutoff=now - DEFAULTS["inactive_cache_days"] * 86400 if name == "cache" else None)})
        cache_preview = self._cache_preview(next(c for c in categories if c["name"] == "cache"), rows, errors, cache_refs)
        release_preview = self._release_preview(rows)
        for category in categories:
            category.pop("cache_items", None)
        categories.insert(0, {"name": "run workspaces", "path": str(self.store.root / "runs"), "present": True,
                           "logical_bytes": sum(r["measurement"]["logical_bytes"] for r in runs),
                           "allocated_bytes": sum(r["measurement"]["allocated_bytes"] for r in runs),
                           "files": sum(r["measurement"]["files"] for r in runs),
                           "complete": all(r["measurement_complete"] for r in runs), "errors": []})
        return {"observed_at": _iso(now), "preview_only": True, "defaults": dict(DEFAULTS),
                "partition": self.partition(), "categories": categories, "runs": runs,
                "cache_preview": cache_preview, "release_retention_preview": release_preview,
                "dependency_review_errors": errors,
                "limits": {"entries": self.max_entries, "scan_seconds": self.max_seconds,
                           "dependency_seconds": self.max_dependency_seconds,
                           "dependency_bytes": self.max_dependency_bytes, "entries_observed": budget["entries"]},
                "coverage": "Only registered state-owned run folders, objects, models, cache and archives. Unregistered run folders, the database, repository sources, external Rust targets/tools and external drives are outside category totals. Logical/allocated totals may double-count hard links; reclaim estimates exclude them.",
                "last_verified_backup": None,
                "backup_notice": "No verified backup receipt is registered with this state. This does not mean an external backup does not exist."}

    def _preview(self, snapshot, run_ids=None):
        known = {r["run_id"] for r in snapshot["runs"]}
        if run_ids is not None and (not isinstance(run_ids, list) or any(not isinstance(key, str) for key in run_ids) or not set(run_ids) <= known):
            raise PolicyError("Preview requires a list of known run IDs")
        selected = [r for r in snapshot["runs"] if run_ids is None or r["run_id"] in run_ids]
        eligible = [r for r in selected if r["eligible"]]
        return {"preview_only": True, "eligible_run_ids": [r["run_id"] for r in eligible],
                "cache_preview": snapshot["cache_preview"], "release_retention_preview": snapshot["release_retention_preview"],
                "reclaimable_bytes": sum(r["detail_bytes"] for r in eligible),
                "complete": not snapshot["dependency_review_errors"] and all(r["measurement_complete"] for r in selected),
                "protected_count": sum(bool(r["protection_reasons"]) for r in selected),
                "selected_count": len(selected), "file_samples": [f for r in eligible for f in r["measurement"]["sample_files"]][:100],
                "preserved": ["All rulebooks and content-addressed objects", "SQLite records, decisions, run summaries and events", "Root run configuration, summary, result and input-manifest JSON", "Protected shared, pinned, active and qualification dependencies"],
                "replay_after_proposed_cleanup": "Full replay would not be guaranteed for runs whose detail files were removed. No files have been removed.",
                "notice": "Preview only. Expiry is not permission to delete. Cache/archive removal, compaction and cloud upload require a later reviewed action."}

    def dashboard(self, now=None):
        snapshot = self._snapshot(now)
        preview = self._preview(snapshot)
        self._trim_samples(snapshot)
        return {**snapshot, "preview": preview}

    def preview(self, run_ids=None, now=None):
        snapshot = self._snapshot(now)
        preview = self._preview(snapshot, run_ids)
        self._trim_samples(snapshot)
        return {**preview, "observed_at": snapshot["observed_at"],
                "runs": snapshot["runs"], "dependency_review_errors": snapshot["dependency_review_errors"]}

    @staticmethod
    def _trim_samples(snapshot):
        # Only the aggregate preview needs a bounded file sample; each run row stays small.
        for row in snapshot["runs"]:
            row["measurement"].pop("sample_files", None)
            row["measurement"].pop("cache_items", None)
