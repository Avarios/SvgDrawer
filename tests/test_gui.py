import base64
import tempfile
import unittest
from pathlib import Path

from PIL import Image
import ezdxf

from svgdrawer.gui import preview_html
from svgdrawer.convert import convert_cad


class PreviewTests(unittest.TestCase):
    def test_preview_embeds_original_and_svg_without_raw_markup(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "image.png"
            Image.new("RGB", (5, 3), "black").save(source)
            svg = b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0Z"/></svg>'
            page = preview_html(source, svg)
            self.assertIn("data:image/png;base64,", page)
            self.assertIn(base64.b64encode(svg).decode("ascii"), page)
            self.assertNotIn(svg.decode(), page)

    def test_cad_preview_is_rendered_and_embedded(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "drawing.dxf"
            doc = ezdxf.new()
            doc.units = 4
            doc.modelspace().add_circle((20, 20), 10, dxfattribs={"color": 1})
            doc.saveas(source)
            original = convert_cad(source, preview=True)
            output = convert_cad(source)
            self.assertIn("#ff0000", original.lower())
            self.assertNotEqual(original, output)
            page = preview_html(source, output.encode(), original)
            self.assertIn("Original (CAD-Darstellung)", page)
            self.assertIn(base64.b64encode(original.encode()).decode("ascii"), page)
