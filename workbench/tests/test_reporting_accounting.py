import hashlib
import json
import shutil
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from inspecta_scp.reporting import accounting, source_counts


class FixtureTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()


class TaskTest(FixtureTest):
    def test_rates_use_elapsed_minutes_and_completed_units(self):
        result = accounting.Task("run", 3, 4, 90, 600, 1.5).measure()
        self.assertEqual(result["coverage"], 0.75)
        self.assertEqual(result["verified_per_minute"], 2)
        self.assertEqual(result["minutes_per_unit"], 0.5)
        self.assertEqual(result["tokens_per_minute"], 400)
        self.assertEqual(result["tokens_per_verified_unit"], 200)
        self.assertEqual(result["dollars_per_verified_unit"], 0.5)

    def test_missing_wall_time_ignores_tool_time_and_supplied_rates(self):
        path = self.root / "tasks.csv"
        path.write_text(
            "case,condition,endpoint,completed,targets,wall_seconds,"
            "context_tokens_measured,tool_seconds,verified_per_minute,coverage\n"
            "sample,A,proof,2,5,,300,60,99,1\n", encoding="utf-8-sig")
        record, = accounting.task_records(path)
        self.assertIsNone(record["tokens_per_minute"])
        table = accounting.productivity([record], "Runs")
        self.assertEqual(table["rows"], [
            ["A", "proof", "2/5 (40.0%)", "—", "—", "—", "300", "150.00"]
        ])

    def test_zero_completion_retains_measured_throughput(self):
        result = accounting.Task("run", 0, 4, 120, 600, 1.5).measure()
        self.assertEqual(result["coverage"], 0)
        self.assertEqual(result["verified_per_minute"], 0)
        self.assertEqual(result["tokens_per_minute"], 300)
        self.assertIsNone(result["minutes_per_unit"])
        self.assertIsNone(result["tokens_per_verified_unit"])
        self.assertIsNone(result["dollars_per_verified_unit"])

    def test_invalid_counts(self):
        for completed, targets in [(0, 0), (-1, 2), (3, 2), (True, 2)]:
            with self.subTest(completed=completed, targets=targets):
                with self.assertRaises(ValueError):
                    accounting.Task("run", completed, targets).measure()

    def test_elapsed_time_uses_timezone_offsets(self):
        start = "2026-01-01T10:00:00Z"
        end = "2026-01-01T05:01:30-05:00"
        self.assertEqual(accounting.elapsed_seconds(start, end), 90)
        self.assertIsNone(accounting.elapsed_seconds(start, None))
        with self.assertRaises(ValueError):
            accounting.elapsed_seconds(end, start)


class UsageTest(FixtureTest):
    rate = dict(model="fixture", source="test", as_of="2026-01-01", tier="standard",
                uncached="2.50", cached="0.25", output="10")

    def receipt(self, call, inputs, cached, output, complete=True, model="fixture"):
        path = self.root / f"{call}.json"
        usage = dict(input_tokens=inputs, cached_input_tokens=cached, output_tokens=output)
        result = dict(usage_complete=complete, usage=usage)
        path.write_text(json.dumps(dict(call_id=call, model=model, result=result)))
        return path

    def test_cached_input_is_included_once_and_priced_separately(self):
        usage = accounting.receipt_usage([
            self.receipt("a", 100, 40, 10), self.receipt("b", 20, 20, 5)
        ])
        self.assertEqual(usage, accounting.Usage("fixture", 60, 60, 15))
        self.assertEqual(usage.total, 135)
        self.assertEqual(usage.price(self.rate), Decimal("0.000315"))

    def test_incomplete_call_prevents_pricing_the_run(self):
        usage = accounting.receipt_usage([
            self.receipt("a", 100, 0, 10, complete=False), self.receipt("b", 20, 0, 5)
        ])
        self.assertIsNone(usage.price(self.rate))

    def test_invalid_receipts(self):
        first = self.receipt("a", 10, 5, 2)
        for other in [first, self.receipt("b", 1, 2, 0),
                      self.receipt("c", 1, 0, 0, model="other")]:
            with self.subTest(other=other), self.assertRaises(ValueError):
                accounting.receipt_usage([first, other])

    def test_invalid_pricing(self):
        usage = accounting.Usage("fixture", 10, 5, 2)
        for change in [dict(model="other"), dict(source=""), dict(tier=""),
                       dict(as_of=""), dict(cached=-1), dict(output="NaN")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                usage.price({**self.rate, **change})


class SourceCountsTest(FixtureTest):
    def setUp(self):
        super().setUp()
        report = self.root / source_counts._REPORT
        report.mkdir(parents=True)
        script = source_counts._REPORT / "count_source_lines.py"
        archived_counter = Path(__file__).resolve().parents[2] / script
        if not archived_counter.is_file():
            self.skipTest(f"Historical source counter required: {script}")
        shutil.copyfile(archived_counter, self.root / script)

        sources = [
            ("SysML v2 + GUMBO", "model.sysml", "sysml", 1, 5,
             'package P {\nlanguage "GUMBO" /*{\n// comment\n\nassume true;\n}*/\n}\n'),
            ("Rust + Verus", "lib.rs", "rust", 0, 6,
             'verus! {\n// }\nfn f() {\nlet s = "}";\n}\n}\nfn outside() {}\n'),
            ("Slang / Scala", "Main.scala", "scala", 0, 1, "// comment\nobject Main {}\n"),
        ]
        groups = ["case_id,group,files,code_lines"]
        files = ["case_id,count_group,path,sha256,lexer_language,gumbo_blocks,code_lines"]
        for group, name, lexer, blocks, lines, text in sources:
            data = text.encode()
            (self.root / name).write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
            groups.append(f"sample,{group},1,{lines}")
            files.append(f"sample,{group},{name},{digest},{lexer},{blocks},{lines}")
        (report / "language-groups.csv").write_text("\n".join(groups))
        (report / "per-file-counts.csv").write_text("\n".join(files))

    def test_wrapper_lines_belong_to_subsets_but_total_counts_each_line_once(self):
        counts = source_counts.census(self.root)
        table = accounting.source_table(counts, [("Build", "sample")])
        self.assertEqual(table["rows"], [["Build", "5", "3", "6", "5", "1", "12"]])
        model = self.root / "model.sysml"
        self.assertEqual(source_counts.model_lines(self.root, [model]), [1, 5, 3, 1])

    def test_changed_source_invalidates_parent_and_subset(self):
        (self.root / "lib.rs").write_text("fn changed() {}")
        with self.assertWarnsRegex(RuntimeWarning, "SHA-256 differs"):
            counts = source_counts.census(self.root)["sample"]
        self.assertIsNone(counts["rust_verus"])
        self.assertIsNone(counts["verus"])
        self.assertEqual(counts["sysml_gumbo"], 5)
