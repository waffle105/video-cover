"""Read-only cover checks. Does not assess text, design, or platform acceptance."""

import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError


def positive_int(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return number


def positive_float(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be finite and positive")
    return number


def parse_ratio(value):
    try:
        left, right = value.split(":")
        a, b = float(left), float(right)
        if not all(math.isfinite(n) and n > 0 for n in (a, b)):
            raise ValueError
        return a / b
    except (ValueError, ZeroDivisionError):
        raise argparse.ArgumentTypeError("use a positive ratio, such as 3:4")


def inspect(path, args):
    result = {"path": str(path.resolve()), "errors": []}
    if not path.is_file():
        result["errors"].append("File does not exist")
        result["passed_file_checks"] = False
        return result
    try:
        with Image.open(path) as source:
            image_format = source.format
            animated = getattr(source, "is_animated", False)
            source.load()
            with ImageOps.exif_transpose(source) as oriented:
                width, height = oriented.size
                mode = oriented.mode
                transparent = False
                if "A" in oriented.getbands() or "transparency" in oriented.info:
                    with oriented.convert("RGBA") as rgba:
                        transparent = rgba.getchannel("A").getextrema()[0] < 255
        file_bytes = path.stat().st_size
        result.update({
            "width": width,
            "height": height,
            "width_height_ratio": round(width / height, 6),
            "format": image_format,
            "mode": mode,
            "bytes": file_bytes,
            "decimal_mb": round(file_bytes / 1_000_000, 4),
            "has_transparent_pixels": transparent,
            "manual_review_required": ["exact text", "thumbnail legibility", "composition", "planned crops"],
        })
        errors = result["errors"]
        if image_format not in ("JPEG", "PNG"):
            errors.append("Expected JPEG or PNG")
        expected_suffixes = {"JPEG": {".jpg", ".jpeg"}, "PNG": {".png"}}
        if image_format in expected_suffixes and path.suffix.lower() not in expected_suffixes[image_format]:
            errors.append("Filename extension does not match actual image format")
        if animated:
            errors.append("Expected a static image")
        if transparent:
            errors.append("Cover has transparent pixels")
        if mode not in ("RGB", "RGBA", "L", "LA", "P"):
            errors.append("Use a standard RGB-compatible image instead of " + mode)
        if args.ratio is not None:
            error = abs((width / height) / args.ratio - 1)
            result["ratio_relative_error"] = round(error, 6)
            if error > args.tolerance:
                errors.append("Aspect ratio differs from target")
        for key, actual in (("width", width), ("height", height)):
            target = getattr(args, key)
            if target is not None and actual != target:
                errors.append(f"Expected {key} {target}, got {actual}")
        for key, actual in (("min_width", width), ("min_height", height)):
            target = getattr(args, key)
            if target is not None and actual < target:
                errors.append(f"Below {key} {target}")
        if args.max_mb is not None and file_bytes >= args.max_mb * 1_000_000:
            errors.append("File must be smaller than the specified decimal MB limit")
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        result["errors"].append(f"Cannot read image: {exc}")
    result["passed_file_checks"] = not result["errors"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs="+", type=Path)
    parser.add_argument("--ratio", type=parse_ratio)
    parser.add_argument("--width", type=positive_int)
    parser.add_argument("--height", type=positive_int)
    parser.add_argument("--min-width", type=positive_int)
    parser.add_argument("--min-height", type=positive_int)
    parser.add_argument("--max-mb", type=positive_float, help="Strict decimal MB upper bound")
    parser.add_argument("--tolerance", type=positive_float, default=0.005, help="Relative ratio error; default 0.5%%")
    args = parser.parse_args()
    results = [inspect(path, args) for path in args.images]
    print(json.dumps(results, ensure_ascii=True, indent=2))
    return 0 if all(item["passed_file_checks"] for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
