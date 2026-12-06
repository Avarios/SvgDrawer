import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageDraw
import ezdxf

from svgdrawer.convert import convert_image, trace_contours


class ContourTests(unittest.TestCase):
    def test_dimension_filter_also_applies_inside_blocks(self):
        from svgdrawer.convert import convert_cad
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "plate.dxf"
            doc = ezdxf.new(setup=True)
            model = doc.modelspace()
            model.add_circle((0, 0), 10)
            doc.saveas(source)
            geometry_only = convert_cad(source)
            block = doc.blocks.new("MEASURES")
            block.add_linear_dim(base=(0, 30), p1=(-10, 0), p2=(10, 0)).render()
            model.add_blockref("MEASURES", (0, 0))
            doc.saveas(source)
            self.assertEqual(convert_cad(source), geometry_only)
            self.assertNotEqual(convert_cad(source, render_dimensions=True), geometry_only)
            self.assertNotEqual(ET.fromstring(convert_cad(source, preview=True)).get("height"),
                                ET.fromstring(geometry_only).get("height"))

    def test_rectangle_has_four_corners(self):
        contours = trace_contours(Image.new("L", (4, 3), 0), 128)
        self.assertEqual(len(contours), 1)
        self.assertEqual(set(contours[0]), {(0, 0), (4, 0), (4, 3), (0, 3)})

    def test_hole_and_diagonal_contacts(self):
        image = Image.new("L", (5, 5), 255)
        for y in range(3):
            for x in range(3):
                image.putpixel((x, y), 0)
        image.putpixel((1, 1), 255)
        image.putpixel((3, 3), 0)
        self.assertEqual(len(trace_contours(image, 128)), 3)

    def test_transparency_and_svg(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "image.png", Path(directory) / "image.svg"
            image = Image.new("RGBA", (2, 1), (0, 0, 0, 0))
            image.putpixel((0, 0), (0, 0, 0, 255))
            image.save(source)
            convert_image(source, output)
            root = ET.parse(output).getroot()
            self.assertEqual(root.attrib["viewBox"], "0 0 2 1")
            self.assertEqual(root[0].attrib["fill-rule"], "evenodd")
            self.assertEqual(root[0].attrib["d"].count(" Z"), 1)
            with self.assertRaises(FileExistsError):
                convert_image(source, output)

    def test_remove_small_components_and_resize(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "image.png", Path(directory) / "image.svg"
            image = Image.new("L", (10, 5), 255)
            image.putpixel((0, 0), 0)
            image.putpixel((4, 2), 0)
            image.putpixel((5, 2), 0)
            image.save(source)
            convert_image(source, output, width_mm=100, min_area=2)
            root = ET.parse(output).getroot()
            self.assertEqual(root.attrib["width"], "100mm")
            self.assertEqual(root.attrib["height"], "50mm")
            self.assertEqual(root[0].attrib["d"].count(" Z"), 1)

    def test_dxf_geometry_and_units(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "shape.dxf", Path(directory) / "shape.svg"
            doc = ezdxf.new()
            doc.units = 1  # inches
            model = doc.modelspace()
            model.add_lwpolyline([(0, 0), (2, 0), (2, 1), (0, 1)], close=True)
            model.add_circle((1, 0.5), 0.2)
            doc.saveas(source)
            convert_image(source, output)
            root = ET.parse(output).getroot()
            self.assertAlmostEqual(float(root.attrib["width"][:-2]), 50.8, places=1)
            self.assertAlmostEqual(float(root.attrib["height"][:-2]), 25.4, places=1)
            self.assertGreater(len(list(root.iter())), 3)

    def test_dwg_requires_converter(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "shape.dwg", Path(directory) / "shape.svg"
            source.write_bytes(b"not a dwg")
            with patch("ezdxf.addons.odafc.is_installed", return_value=False):
                with self.assertRaisesRegex(ValueError, "ODA File Converter"):
                    convert_image(source, output)

    def test_horizontal_dxf_line(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "line.dxf", Path(directory) / "line.svg"
            doc = ezdxf.new()
            doc.units = 4
            doc.modelspace().add_line((0, 0), (10, 0))
            doc.saveas(source)
            convert_image(source, output)
            self.assertIn("viewBox", ET.parse(output).getroot().attrib)

    def test_curves_keep_hole_and_support_resize(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "ring.png", Path(directory) / "ring.svg"
            image = Image.new("L", (100, 100), 255)
            draw = ImageDraw.Draw(image)
            draw.ellipse((10, 10, 90, 90), fill=0)
            draw.ellipse((30, 30, 70, 70), fill=255)
            image.save(source)
            convert_image(source, output, width_mm=50, curves=True)
            root = ET.parse(output).getroot()
            self.assertEqual(root.attrib["width"], "50mm")
            self.assertEqual(root.attrib["height"], "50mm")
            path = root[0].attrib["d"]
            self.assertTrue("C" in path or "c" in path)
            self.assertEqual(path.upper().count("Z"), 2)

    def test_real_dwg_roundtrip_when_oda_available(self):
        from ezdxf.addons import odafc
        oda = Path(__file__).resolve().parent.parent / ".oda" / "ODAFileConverter.exe"
        if not oda.is_file():
            self.skipTest("Local ODA File Converter not available")
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            doc = ezdxf.new("R2018")
            doc.units = 4
            doc.modelspace().add_circle((20, 20), 10)
            doc.saveas(folder / "test.dxf")
            previous = ezdxf.options.get("odafc-addon", "win_exec_path")
            try:
                ezdxf.options.set("odafc-addon", "win_exec_path", str(oda))
                odafc.convert(folder / "test.dxf", folder / "test.dwg")
            finally:
                ezdxf.options.set("odafc-addon", "win_exec_path", previous)
            convert_image(folder / "test.dwg", folder / "test.svg", oda_path=oda)
            from svgdrawer.convert import convert_cad
            preview = ET.fromstring(convert_cad(folder / "test.dwg", oda_path=oda, preview=True))
            self.assertIn("viewBox", preview.attrib)
            root = ET.parse(folder / "test.svg").getroot()
            self.assertAlmostEqual(float(root.attrib["width"][:-2]), 20.0)
            self.assertAlmostEqual(float(root.attrib["height"][:-2]), 20.0)


if __name__ == "__main__":
    unittest.main()
