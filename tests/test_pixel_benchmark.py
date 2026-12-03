import pathlib
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import pixel_benchmark
import series_integrity as si
@unittest.skipIf(si.Image is None,"Pillow optional")
class PixelBenchmarkTests(unittest.TestCase):
    def test_labeled_actual_rasters(self):
        r=pixel_benchmark.evaluate()
        self.assertEqual(len(r["cases"]),4)
        self.assertEqual(r["false_positives"],0)
        self.assertEqual(r["false_negatives"],0)
        self.assertTrue(all(c["correct"] for c in r["cases"]))
