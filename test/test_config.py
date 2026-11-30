import tempfile
import unittest
from pathlib import Path

from virtual_robot_connection.connection import visual_from_yaml


class VisualConfigTests(unittest.TestCase):
    def test_visual_fields_only_and_physical_baseline(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "robot.yaml"
            path.write_text("name: prueba\ncolor_rgba: [0.1, 0.2, 0.3, 1.0]\n"
                            "wheel_radius_m: 0.0325\n", encoding="utf-8")
            self.assertEqual(visual_from_yaml(str(path))["name"], "prueba")
            path.write_text("wheel_radius_m: 0.05\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                visual_from_yaml(str(path))
