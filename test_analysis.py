"""Regression checks for the portfolio refactor, using only synthetic inputs."""
import tempfile
import unittest
from pathlib import Path

from analyze import read_export, summarize
from make_demo import write_demo


class AnalysisTests(unittest.TestCase):
    def test_synthetic_field_scenarios(self):
        with tempfile.TemporaryDirectory() as directory:
            for separated in (False, True):
                with self.subTest(separated=separated):
                    path = Path(directory) / "synthetic.tsv"
                    write_demo(path, separation=separated)
                    data = read_export(path)
                    stats, _ = summarize(data)
                    self.assertEqual(stats["metadata"]["rows"], 120)
                    self.assertEqual(stats["metadata"]["B_range_G"], [30.0, 30.0])
                    for channel, sign in (("normalized_BD_mV", 1), ("normalized_AC_mV", -1)):
                        info = stats[channel]
                        self.assertEqual([group["n"] for group in info["groups"]], [40, 40, 40])
                        contrast = info["temperature_matched_contrasts"][0]
                        if separated:
                            self.assertGreater(contrast["mean"] * sign, 3.5)
                            self.assertTrue(all(value * sign > 3.5 for value in contrast["95pct_block_bootstrap_CI"]))
                        else:
                            self.assertLess(abs(contrast["mean"]), .02)

    def test_zero_field_does_not_produce_proxy(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.tsv"
            write_demo(path, separation=False)
            data = read_export(path)
            data["B-Field (Gauss)"][1] = 0
            stats, metrics = summarize(data)
            self.assertNotIn("apparent_BD_m2_C", metrics)
            self.assertIn("normalized_BD_mV", stats)


if __name__ == "__main__":
    unittest.main()
