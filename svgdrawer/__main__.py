import argparse
import sys
from pathlib import Path
import re

from .convert import convert_image, SUPPORTED_EXTENSIONS


def millimeters(value):
    match = re.fullmatch(r"\s*([+]?(?:\d+(?:\.\d*)?|\.\d+))\s*(?:mm)?\s*", value, re.I)
    if not match or float(match.group(1)) <= 0:
        raise argparse.ArgumentTypeError("Enter a positive size in millimeters, e.g. 100mm")
    return float(match.group(1))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Convert images and CAD drawings to SVG.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("gui", help="Open the graphical interface")
    convert = commands.add_parser("convert", help="Convert an image to SVG")
    convert.add_argument("input", type=Path, help="Input image or CAD file")
    convert.add_argument("-o", "--output", type=Path, required=True, help="Output SVG file")
    batch = commands.add_parser("batch", help="Convert supported files in a directory")
    batch.add_argument("input", type=Path, help="Input directory (not recursive)")
    batch.add_argument("-o", "--output", type=Path, required=True, help="Output directory")
    add_options(convert)
    add_options(batch)
    args = parser.parse_args(argv)
    if args.command == "gui":
        from .gui import launch
        return launch()
    if not 0 <= args.threshold <= 255:
        parser.error("--threshold must be between 0 and 255")
    if args.command == "batch":
        return convert_batch(args)
    try:
        run_conversion(args, args.input, args.output)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"SVG saved: {args.output}")
    return 0


def add_options(convert):
    convert.add_argument("--render-dimensions", action="store_true", help="Include CAD dimensions in the SVG")
    convert.add_argument("--threshold", type=int, default=128, help="Black/white threshold (0–255; default: 128)")
    convert.add_argument("--min-area", type=int, default=1, help="Discard raster regions smaller than this many pixels (default: 1)")
    convert.add_argument("--smooth", type=float, default=0, help="Blur radius in pixels before tracing (default: 0)")
    convert.add_argument("--curves", action="store_true", help="Trace raster images with smooth Bezier curves")
    convert.add_argument("--oda", type=Path, help="Path to ODA File Converter for DWG input")
    size = convert.add_mutually_exclusive_group()
    size.add_argument("--width", type=millimeters, help="Output width in millimeters, e.g. 100mm")
    size.add_argument("--height", type=millimeters, help="Output height in millimeters, e.g. 50mm")
    convert.add_argument("--force", action="store_true", help="Overwrite an existing output file")


def run_conversion(args, source, output):
    convert_image(source, output, args.threshold, args.force, args.width, args.height,
                  args.min_area, args.smooth, args.curves, args.oda, render_dimensions=args.render_dimensions)


def convert_batch(args):
    if not args.input.is_dir():
        print(f"Error: input directory not found: {args.input}", file=sys.stderr)
        return 1
    sources = sorted((p for p in args.input.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS), key=lambda p: p.name.casefold())
    if not sources:
        print("Error: input directory contains no supported files", file=sys.stderr)
        return 1
    names = [p.with_suffix('.svg').name.casefold() for p in sources]
    if len(set(names)) != len(names):
        print("Error: multiple input files would produce the same SVG filename", file=sys.stderr)
        return 1
    try:
        args.output.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    failed = 0
    for source in sources:
        output = args.output / source.with_suffix('.svg').name
        try:
            run_conversion(args, source, output)
            print(f"SVG saved: {output}")
        except (OSError, ValueError) as exc:
            failed += 1
            print(f"Error: {source}: {exc}", file=sys.stderr)
    print(f"Processed: {len(sources) - failed} succeeded, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
