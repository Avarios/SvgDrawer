import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image


def cli(*args):
    return subprocess.run([sys.executable, "-m", "svgdrawer", *map(str, args)],
                          capture_output=True, text=True)


class CommandLineTests(unittest.TestCase):
    def test_batch_and_additional_formats(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "source", root / "output"
            source.mkdir()
            for name in ("one.bmp", "two.tiff", "three.webp"):
                Image.new("RGB", (8, 8), "black").save(source / name)
            (source / "ignore.txt").write_text("hello")
            result = cli("batch", source, "-o", output, "--width", "20mm")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(list(output.glob("*.svg"))), 3)
            self.assertEqual(ET.parse(output / "two.svg").getroot().get("width"), "20mm")
            result = cli("batch", source, "-o", output)
            self.assertEqual(result.returncode, 1)
            self.assertIn("3 failed", result.stdout)

    def test_name_collisions_are_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("same.png", "same.jpg"):
                Image.new("RGB", (2, 2), "black").save(root / name)
            result = cli("batch", root, "-o", root / "output", "--force")
            self.assertEqual(result.returncode, 1)
            self.assertIn("same SVG filename", result.stderr)
            self.assertFalse((root / "output").exists())

    def test_multiframe_image_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = Image.new("RGB", (3, 3), "black")
            first.save(root / "pages.tiff", save_all=True, append_images=[Image.new("RGB", (3, 3), "white")])
            result = cli("convert", root / "pages.tiff", "-o", root / "out.svg")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Multi-page", result.stderr)
            self.assertFalse((root / "out.svg").exists())
