"""Entry point for the Windows desktop build."""
import sys


def main():
    if "--self-test" in sys.argv:
        import tempfile
        from pathlib import Path
        from PIL import Image
        import ezdxf
        import vtracer
        from svgdrawer.convert import convert_image
        from svgdrawer.gui import preview_html
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            Image.new("RGB", (10, 10), "black").save(folder / "image.png")
            convert_image(folder / "image.png", folder / "image.svg", curves=True)
            preview_html(folder / "image.png", (folder / "image.svg").read_bytes())
            doc = ezdxf.new()
            doc.units = 4
            doc.modelspace().add_circle((10, 10), 5)
            doc.saveas(folder / "drawing.dxf")
            convert_image(folder / "drawing.dxf", folder / "drawing.svg")
        return 0
    from svgdrawer.gui import launch
    return launch()


if __name__ == "__main__":
    sys.exit(main())
