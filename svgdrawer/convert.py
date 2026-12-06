"""Convert dark pixels to filled SVG paths, preserving transparent backgrounds."""
from pathlib import Path
from collections import deque
import math
import sys
import xml.etree.ElementTree as ET

from PIL import Image, ImageOps, ImageFilter

RASTER_FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".bmp": "BMP",
                  ".tif": "TIFF", ".tiff": "TIFF", ".webp": "WEBP"}
SUPPORTED_EXTENSIONS = frozenset(RASTER_FORMATS) | {".dxf", ".dwg"}


def trace_contours(gray, threshold):
    """Trace oriented pixel boundaries; diagonal contacts stay separate."""
    width, height = gray.size
    pixels = gray.load()
    edges = {}

    def dark(x, y):
        return 0 <= x < width and 0 <= y < height and pixels[x, y] < threshold

    def add(start, end):
        edges.setdefault(start, set()).add(end)

    for y in range(height):
        for x in range(width):
            if not dark(x, y):
                continue
            if not dark(x, y - 1):
                add((x, y), (x + 1, y))
            if not dark(x + 1, y):
                add((x + 1, y), (x + 1, y + 1))
            if not dark(x, y + 1):
                add((x + 1, y + 1), (x, y + 1))
            if not dark(x - 1, y):
                add((x, y + 1), (x, y))

    directions = {(1, 0): 0, (0, 1): 1, (-1, 0): 2, (0, -1): 3}
    contours = []
    while edges:
        start = next(iter(edges))
        current = start
        points = [start]
        previous_direction = None
        while True:
            options = edges[current]
            if previous_direction is None:
                target = min(options)
            else:
                def priority(point):
                    direction = directions[(point[0] - current[0], point[1] - current[1])]
                    turn = (direction - previous_direction) % 4
                    return {1: 0, 0: 1, 3: 2, 2: 3}[turn]
                target = min(options, key=priority)
            options.remove(target)
            if not options:
                del edges[current]
            previous_direction = directions[(target[0] - current[0], target[1] - current[1])]
            current = target
            if current == start:
                break
            points.append(current)

        # Straight segments need only their endpoints, including across closure.
        corners = []
        for index, point in enumerate(points):
            before, after = points[index - 1], points[(index + 1) % len(points)]
            if (point[0] - before[0]) * (after[1] - point[1]) != (point[1] - before[1]) * (after[0] - point[0]):
                corners.append(point)
        contours.append(corners)
    return contours


def remove_small_components(gray, threshold, minimum):
    if minimum <= 1:
        return
    width, height = gray.size
    pixels = gray.load()
    visited = set()
    for y in range(height):
        for x in range(width):
            if pixels[x, y] >= threshold or (x, y) in visited:
                continue
            queue = deque([(x, y)])
            visited.add((x, y))
            component = []
            while queue:
                px, py = queue.popleft()
                component.append((px, py))
                for nx, ny in ((px-1, py), (px+1, py), (px, py-1), (px, py+1)):
                    if 0 <= nx < width and 0 <= ny < height and (nx, ny) not in visited and pixels[nx, ny] < threshold:
                        visited.add((nx, ny))
                        queue.append((nx, ny))
            if len(component) < minimum:
                for px, py in component:
                    pixels[px, py] = 255


def convert_image(source: Path, destination: Path, threshold: int = 128, force: bool = False,
                  width_mm=None, height_mm=None, min_area=1, smooth=0, curves=False, oda_path=None,
                  render_dimensions=False):
    if source.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("Input must be PNG, JPEG, BMP, TIFF, WebP, DXF or DWG")
    if destination.suffix.lower() != ".svg":
        raise ValueError("Output must have the .svg extension")
    if source.resolve() == destination.resolve():
        raise ValueError("Input and output must be different files")
    if not 0 <= threshold <= 255:
        raise ValueError("Threshold must be between 0 and 255")
    if min_area < 1:
        raise ValueError("Minimum area must be at least 1")
    if not math.isfinite(smooth) or smooth < 0:
        raise ValueError("Smoothing must be a non-negative finite radius")
    if width_mm is not None and height_mm is not None:
        raise ValueError("Specify width or height, not both")
    for dimension in (width_mm, height_mm):
        if dimension is not None and (not math.isfinite(dimension) or dimension <= 0):
            raise ValueError("Size must be a positive finite number in millimeters")

    if source.suffix.lower() in {".dxf", ".dwg"}:
        svg = convert_cad(source, oda_path, render_dimensions=render_dimensions)
    else:
        svg = convert_raster(source, threshold, min_area, smooth, curves)
    if width_mm is not None or height_mm is not None:
        root = ET.fromstring(svg)
        viewbox = [float(value) for value in root.attrib["viewBox"].replace(",", " ").split()]
        if viewbox[2] <= 0 or viewbox[3] <= 0:
            raise ValueError("Cannot resize an SVG with empty dimensions")
        if width_mm is not None:
            height_mm = width_mm * viewbox[3] / viewbox[2]
        else:
            width_mm = height_mm * viewbox[2] / viewbox[3]
        root.set("width", f"{width_mm:.8g}mm")
        root.set("height", f"{height_mm:.8g}mm")
        svg = ET.tostring(root, encoding="unicode")
    with destination.open("w" if force else "x", encoding="utf-8", newline="\n") as output:
        output.write(svg)


def convert_raster(source, threshold, min_area, smooth, curves=False):

    with Image.open(source) as image:
        if image.format != RASTER_FORMATS[source.suffix.lower()]:
            raise ValueError("Input file content does not match its extension")
        if getattr(image, "n_frames", 1) != 1:
            raise ValueError("Multi-page or animated images are not supported")
        image = ImageOps.exif_transpose(image).convert("RGBA")
        background = Image.new("RGBA", image.size, "white")
        background.alpha_composite(image)
        gray = background.convert("L")
        if smooth:
            gray = gray.filter(ImageFilter.GaussianBlur(radius=smooth))
        width, height = gray.size
        remove_small_components(gray, threshold, min_area)
        if curves:
            import vtracer
            binary = gray.point(lambda value: 0 if value < threshold else 255).convert("RGBA")
            config = vtracer.Config(clustering="bw", mode="spline", filter_speckle=0)
            root = ET.fromstring(vtracer.convert_pixels(binary.tobytes(), width, height, config))
            root.set("viewBox", f"0 0 {width} {height}")
            return ET.tostring(root, encoding="unicode")
        contours = trace_contours(gray, threshold)
        paths = ["M" + " L".join(f"{x} {y}" for x, y in contour) + " Z" for contour in contours]

    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}">\n'
           f'  <path fill="black" fill-rule="evenodd" d="{" ".join(paths)}"/>\n</svg>\n')


def convert_cad(source, oda_path=None, *, preview=False, notices=None, render_dimensions=False):
    import ezdxf
    from ezdxf import units
    from ezdxf.addons import odafc
    from ezdxf.addons.drawing import Frontend, RenderContext, layout, svg
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration

    class ReportingFrontend(Frontend):
        def draw_entity(self, entity, properties):
            if not (preview or render_dimensions):
                kind = entity.dxftype()
                if kind in {"DIMENSION", "ARC_DIMENSION", "LARGE_RADIAL_DIMENSION"}:
                    return
                # Some CAD exporters store dimension callouts as proxy graphics.
                if kind == "ACAD_PROXY_ENTITY" and properties.layer.casefold() in {
                    "bemassung", "bemassungen", "dimension", "dimensions",
                }:
                    return
            super().draw_entity(entity, properties)

        def skip_entity(self, entity, message):
            if message == "unsupported":
                if notices is not None:
                    notices.add(f"Übersprungener Elementtyp: {entity.dxftype()}")
                print(f"Warning: unsupported DXF entity {entity.dxftype()}", file=sys.stderr)

    if not source.is_file():
        raise FileNotFoundError(f"Input file not found: {source}")
    try:
        if source.suffix.lower() == ".dwg":
            app_root = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
            bundled = app_root / ".oda" / "ODAFileConverter.exe"
            selected = Path(oda_path).expanduser().resolve() if oda_path else (bundled if bundled.is_file() else None)
            if selected and not selected.is_file():
                raise ValueError(f"ODA File Converter not found: {selected}")
            key = "win_exec_path" if sys.platform == "win32" else "unix_exec_path"
            previous = ezdxf.options.get("odafc-addon", key)
            try:
                if selected:
                    ezdxf.options.set("odafc-addon", key, str(selected))
                if not odafc.is_installed():
                    raise ValueError("DWG requires ODA File Converter; install it or pass --oda PATH")
                try:
                    document = odafc.readfile(source)
                except UnicodeEncodeError as exc:
                    if exc.encoding != "ascii":
                        raise
                    # Modern DXF stores ACIS solids as binary data instead of SAT text.
                    document = odafc.readfile(source, version="R2018")
            finally:
                ezdxf.options.set("odafc-addon", key, previous)
        else:
            document = ezdxf.readfile(source)
    except (ezdxf.DXFError, odafc.ODAFCError) as exc:
        raise ValueError(f"Cannot read CAD file: {exc}") from exc

    source_units = document.header.get("$INSUNITS", 0)
    try:
        factor = units.conversion_factor(source_units, units.MM)
        if notices is not None:
            notices.add(f"Einheit laut Zeichnung: {units.unit_name(source_units)} (1 Einheit = {factor:g} mm).")
    except (ValueError, TypeError, IndexError):
        factor = 1.0
        if notices is not None:
            notices.add("CAD-Einheit fehlt oder wird nicht unterstützt. Eine Zeichnungseinheit wird als 1 mm behandelt.")
        print("Warning: CAD units are unspecified or unsupported; assuming millimeters", file=sys.stderr)
    backend = svg.SVGBackend()
    config = (Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.COLOR)
              if preview else Configuration(background_policy=BackgroundPolicy.OFF, color_policy=ColorPolicy.BLACK))
    ReportingFrontend(RenderContext(document), backend, config=config).draw_layout(document.modelspace(), finalize=True)
    bounds = backend.player().bbox()
    if not bounds.has_data:
        raise ValueError("CAD drawing has no renderable geometry")
    if bounds.size.x == 0 or bounds.size.y == 0:
        from ezdxf.math import BoundingBox2d
        # A horizontal or vertical line still needs a nonzero SVG viewport.
        epsilon = max(max(bounds.size.x, bounds.size.y, 1) * 0.001, 0.1 / factor)
        bounds = BoundingBox2d([(bounds.extmin.x - (epsilon if bounds.size.x == 0 else 0),
                                 bounds.extmin.y - (epsilon if bounds.size.y == 0 else 0)),
                                (bounds.extmax.x + (epsilon if bounds.size.x == 0 else 0),
                                 bounds.extmax.y + (epsilon if bounds.size.y == 0 else 0))])
    result = backend.get_string(layout.Page(0, 0), settings=layout.Settings(scale=factor), render_box=bounds)
    root = ET.fromstring(result)
    if "viewBox" not in root.attrib:
        raise ValueError("CAD drawing has no renderable two-dimensional area")
    return result
