import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from PIL import Image

SCRIPT = Path(__file__).parents[1] / "scripts" / "arxiv_digest.py"
SPEC = importlib.util.spec_from_file_location("digest_reliability", SCRIPT)
d = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = d
SPEC.loader.exec_module(d)
UTC = timezone.utc
PAPER = {"arxiv_id": "2609.00001", "versioned_id": "2609.00001v1", "title": "Pending paper"}


class ScreeningTests(unittest.TestCase):
    def setup_run(self, root, status="pending"):
        run = root / "runtime/runs/20260918"
        run.mkdir(parents=True)
        prepared = {"candidates": [PAPER], "window": {"start": "2026-09-17T00:00:00+00:00", "end": "2026-09-18T05:00:00+00:00"}}
        state = d.new_state()
        d.atomic_write_json(d.Paths(root, "20260918").state, state)
        skill = d.release_identity(SCRIPT.parent.parent)
        prepared.update(schema_version=3, state_sha256=d.json_hash(state), coverage={"status": "covered"},
                        skill={"version": skill["version"], "fingerprint": skill["fingerprint"]})
        d.atomic_write_json(run / "state-before.json", state)
        selected = {"paper_ids": [], "decisions": {PAPER["versioned_id"]: {"status": status, "stage": "abstract", "reason": "Full text unavailable" if status == "pending" else "Task is off-topic", "gate": "off_topic"}}}
        d.atomic_write_json(run / "prepared.json", prepared)
        d.atomic_write_json(run / "selected.json", selected)
        d.atomic_write_text(run / "digest.md", d.format_digest(prepared, "20260918", [], [], selected["decisions"]))
        return run, prepared

    def receipt(self, root, run):
        path = d.publication_manifest(root, run / "prepared.json", run / "selected.json", run / "digest.md")
        manifest = d.load_json(path, {})
        commit = "a" * 40
        tree = {"commit_sha": commit, "tree": [{**x, "type": "blob"} for x in manifest["files"]]}
        receipt = run / "receipt.json"
        d.atomic_write_json(receipt, d.verify_publication(root, manifest, tree, commit))
        return receipt

    def test_missing_decision_blocks_finish_and_state_creation(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, _ = self.setup_run(root)
            d.atomic_write_json(run / "selected.json", {"paper_ids": []})
            with self.assertRaisesRegex(ValueError, "every candidate"):
                d.finish(root, run / "prepared.json", run / "digest.md", run / "selected.json")
            self.assertEqual({}, d.read_state(d.Paths(root, "20260918").state)["completed_runs"])

    def test_pending_is_not_screened_and_survives_outside_next_window(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, _ = self.setup_run(root)
            result = d.finish(root, run / "prepared.json", run / "digest.md", run / "selected.json", receipt_path=self.receipt(root, run))
            state = d.load_json(d.Paths(root, "20260918").state, {})
            self.assertNotIn(PAPER["versioned_id"], state["screened_versions"])
            self.assertEqual("partial", d.load_json(result, {})["status"])
            next_run = d.prepare(root, now=datetime(2026, 9, 19, 5, tzinfo=UTC))
            self.assertEqual([PAPER], d.load_json(next_run, {})["candidates"])

    def test_excluded_is_screened(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, _ = self.setup_run(root, "excluded")
            d.finish(root, run / "prepared.json", run / "digest.md", run / "selected.json", receipt_path=self.receipt(root, run))
            self.assertIn(PAPER["versioned_id"], d.load_json(d.Paths(root, "20260918").state, {})["screened_versions"])

    def test_preview_never_changes_existing_state(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, _ = self.setup_run(root)
            state_path = d.Paths(root, "20260918").state
            d.atomic_write_json(state_path, {**d.new_state(), "sentinel": "keep"})
            before = state_path.read_bytes()
            result = d.finish(root, run / "prepared.json", run / "digest.md", run / "selected.json", preview=True)
            self.assertEqual(before, state_path.read_bytes())
            self.assertEqual("validated_preview", d.load_json(result, {})["status"])

    def test_existing_prepared_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, _ = self.setup_run(root)
            before = (run / "prepared.json").read_bytes()
            with self.assertRaisesRegex(ValueError, "run already exists"):
                d.prepare(root, now=datetime(2026, 9, 18, 5, tzinfo=UTC))
            self.assertEqual(before, (run / "prepared.json").read_bytes())

    def test_selected_decision_requires_selected_id(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, prepared = self.setup_run(root, "selected")
            with self.assertRaises(ValueError):
                d.read_screening(prepared, run / "selected.json")


class RssCoverageTests(unittest.TestCase):
    def coverage(self, start, end, batch, previous="", skipped=None):
        return d.announcement_coverage(
            [{"announcement_at": batch.isoformat(), "skipped_days": sorted(skipped or set())}],
            {"last_rss_batch": previous}, start, end)

    def test_stale_feed_does_not_certify_empty_window(self):
        result = self.coverage(datetime(2026,9,17,6,tzinfo=UTC), datetime(2026,9,18,5,tzinfo=UTC), datetime(2026,9,17,5,tzinfo=UTC))
        self.assertEqual("limited", result["status"])
        self.assertIn("2026-09-18", result["missing_announcement_dates"])

    def test_30_hour_jitter_uses_contiguous_batch(self):
        result = self.coverage(datetime(2026,9,16,23,tzinfo=UTC), datetime(2026,9,18,5,6,tzinfo=UTC), datetime(2026,9,18,5,tzinfo=UTC), "2026-09-17T05:00:00+00:00")
        self.assertEqual("covered", result["status"])

    def test_missing_weekday_batch_is_explicit(self):
        result = self.coverage(datetime(2026,9,15,23,tzinfo=UTC), datetime(2026,9,18,5,6,tzinfo=UTC), datetime(2026,9,18,5,tzinfo=UTC), "2026-09-16T05:00:00+00:00")
        self.assertEqual(["2026-09-17"], result["missing_announcement_dates"])

    def test_declared_weekend_can_bridge_known_batches(self):
        result = self.coverage(datetime(2026,9,18,0,tzinfo=UTC), datetime(2026,9,21,5,6,tzinfo=UTC), datetime(2026,9,21,5,tzinfo=UTC), "2026-09-18T05:00:00+00:00", {"saturday", "sunday"})
        self.assertEqual("covered", result["status"])

    def test_bootstrap_does_not_claim_historical_announcement_coverage(self):
        result = self.coverage(datetime(2026,9,15,5,tzinfo=UTC), datetime(2026,9,18,5,6,tzinfo=UTC), datetime(2026,9,18,5,tzinfo=UTC))
        self.assertEqual("limited", result["status"])


class AssetTests(unittest.TestCase):
    def test_fake_png_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            img = Path(td)/"a.png"; img.write_bytes(b"png")
            errors = d.validate_figures("## 关键方法\n\n![图](assets/a.png)", {"selected_figures": [{"path": str(img)}]}, Path(td))
            self.assertTrue(any("cannot be decoded" in e for e in errors))

    def test_truncated_png_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            img = Path(td)/"a.png"; Image.new("RGB", (30,30)).save(img)
            img.write_bytes(img.read_bytes()[:40])
            self.assertTrue(d.validate_figures("## 关键方法\n\n![图](a.png)", {"selected_figures": [{"path": str(img)}]}, Path(td)))

    def test_same_basename_wrong_directory_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); img=root/"assets/a.png"; img.parent.mkdir(); Image.new("RGB",(8,8)).save(img)
            manifest={"selected_figures":[{"path":str(img)}]}
            self.assertTrue(d.validate_figures("![图](wrong/a.png)",manifest,root))
            self.assertEqual([],d.validate_figures("![图](assets/a.png)",manifest,root))

if __name__ == "__main__":
    unittest.main()
