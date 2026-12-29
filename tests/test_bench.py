from __future__ import annotations

import json
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path

from reelskit import process_memory
from reelskit.motion import bench
from reelskit.motion.spec import MotionSpec


def result(quality: str, workers: int, fps: float, seconds: float = 10) -> bench.Result:
    return bench.Result(quality, "720p", workers, seconds, fps, 100)


class BenchTest(unittest.TestCase):
    def test_runs_that_would_pass_the_budget_are_left_out(self) -> None:
        now = [0.0]

        def measure(spec: MotionSpec, root: Path, quality: str, workers: int) -> bench.Result:
            self.assertTrue((root / spec.page).is_file())
            now[0] += 40
            return result(quality, workers, workers, 40)

        done: list[bench.Result] = []
        results, skipped = bench.run(["standard"], [4, 8, 2], 100, done.append, measure, lambda: now[0])
        self.assertEqual(results, done)
        self.assertEqual([item.workers for item in results], [4, 8])
        self.assertEqual(skipped, [("standard", 2)])

    def test_fewest_workers_near_the_fastest_are_recommended(self) -> None:
        results: Sequence[bench.Result] = [
            result("standard", 4, 9.8),
            result("standard", 8, 10),
            result("standard", 2, 6),
            result("draft", 8, 40),
        ]
        self.assertEqual(bench.recommended(results), 4)
        self.assertEqual(
            bench.recommended([result("standard", 4, 5), result("draft", 1, 9), result("draft", 2, 20)]), 2
        )

    def test_compare_gives_the_difference_in_percent(self) -> None:
        old = [result("draft", 2, 20), result("draft", 4, 30)]
        self.assertEqual(bench.changes(old, [result("draft", 2, 25)]), [("draft", 2, 20, 25, 25.0)])

    def test_a_saved_result_is_read_again_and_another_file_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.json"
            results = [result("draft", 2, 20)]
            path.write_text(json.dumps(bench.document(results)), encoding="utf-8")
            self.assertEqual(bench.load(path), results)
            path.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not a result"):
                bench.load(path)

    def test_memory_counts_the_descendants_only(self) -> None:
        self.assertEqual(process_memory.tree_bytes([(1, 0, 5), (2, 1, 7), (3, 2, 1), (4, 0, 100)], 1), 13)
        self.assertGreater(process_memory.used_bytes(), 1_000_000)
