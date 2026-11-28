import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import formal_matrix_data as data
import collect_formal_matrix as collector


class FormalMatrixTests(unittest.TestCase):
    def test_map_shape_contract(self):
        shapes = data.map_shapes()
        self.assertEqual(len(shapes), 318)
        self.assertEqual(len(set(shapes)), 318)
        self.assertTrue(all(data.validate_shape(shape) == shape for shape in shapes))
        self.assertIn((1536, 64, 8192), shapes)
        self.assertIn((32, 1024, 8192), shapes)
        self.assertNotIn((768, 1024, 8192), shapes)

    def test_confirm_contract_and_schedule(self):
        shapes = data.load_confirm_shapes([
            [32, 1, 32], [128, 4, 33], [768, 1, 512],
            [128, 64, 512], [32, 64, 8192], [768, 16, 8192],
        ])
        jobs = collector.schedule(shapes, 5, "confirm")
        self.assertEqual(len(jobs), 30)
        self.assertEqual(set(jobs), {(shape, replica) for shape in shapes for replica in range(5)})
        self.assertEqual(jobs, collector.schedule(shapes, 5, "confirm"))

    def test_confirm_shape_file(self):
        with tempfile.TemporaryDirectory() as temp:
            path = pathlib.Path(temp) / "shapes.json"
            path.write_text(json.dumps({"shapes": [
                [32, 1, 32], [128, 4, 33], [768, 1, 512],
                [128, 64, 512], [32, 64, 8192], [768, 16, 8192],
            ]}))
            shapes, warmups, repetitions, replicates = collector.load_shapes("confirm", path)
            self.assertEqual((warmups, repetitions, replicates), (5, 30, 5))
            self.assertEqual(len(shapes), 6)

    def test_timeout_tiers(self):
        self.assertEqual(data.timeout_for((32, 1, 32), "map"), 300)
        self.assertEqual(data.timeout_for((1536, 64, 8192), "map"), 600)
        self.assertEqual(data.timeout_for((768, 256, 8192), "confirm"), 3600)


if __name__ == "__main__":
    unittest.main()
