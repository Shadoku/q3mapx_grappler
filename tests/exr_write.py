"""The linear light pages' OpenEXR writer, read back by the tests' own reader.
SPDX-License-Identifier: GPL-3.0-or-later."""
import argparse
import math
from pathlib import Path
import struct
import subprocess

import exr

LARGEST_HALF = 65504.0


def half(value):
    """What the writer stores: rounded to the nearest half, held at the largest, negative as 0."""
    if not value > 0:
        return 0.0
    if value >= LARGEST_HALF:
        return LARGEST_HALF
    try:
        return struct.unpack("<e", struct.pack("<e", value))[0]
    except OverflowError:
        return LARGEST_HALF


def tiny():
    values = [0.0, 0.5, 1.0, 2.0, 0.25, 3.5, 1000.0, 0.001, 70000.0,
              -1.0, 1.0 / 3, 65504.0, 0.0001, 1e-7, 15.6, 0.75, 0.125, 0.0625]
    return 3, 2, [[tuple(values[(y * 3 + x) * 3:(y * 3 + x) * 3 + 3]) for x in range(3)] for y in range(2)]


def big():
    """The image tests/exr_write.cpp writes, in single precision as it computes it."""
    f32 = lambda v: struct.unpack("<f", struct.pack("<f", v))[0]
    width, height = 37, 41
    rows = []
    for y in range(height):
        rows.append([(f32(f32(x * f32(0.37)) + f32(y * f32(0.011))),
                      f32(f32(math.pow(1.3, (x + y) % 50)) * f32(0.001)),
                      90000.0 if (x * 7 + y * 13) % 23 == 0 else f32(y / height)) for x in range(width)])
    return width, height, rows


def check(path, width, height, rows, compression):
    image = exr.read(path)
    assert image["compression"] == compression, image["compression"]
    assert (image["width"], image["height"]) == (width, height)
    assert image["data_window"] == image["display_window"] == (0, 0, width - 1, height - 1)
    assert [c[:2] for c in image["channels"]] == [("B", 1), ("G", 1), ("R", 1)], image["channels"]
    assert all(c[2:] == (0, 1, 1) for c in image["channels"]), image["channels"]
    assert image["line_order"] == 0
    attributes = image["attributes"]
    assert struct.unpack("<f", attributes["pixelAspectRatio"][1]) == (1.0,)
    assert struct.unpack("<2f", attributes["screenWindowCenter"][1]) == (0.0, 0.0)
    assert struct.unpack("<f", attributes["screenWindowWidth"][1]) == (1.0,)
    assert len(image["offsets"]) == (height + 15) // 16 if compression == "ZIP" else height
    got = exr.rgb_rows(image)
    for y in range(height):
        for x in range(width):
            expected = tuple(half(v) for v in rows[y][x])
            # Single precision rounding of the inputs can move a value across a half's tie point.
            assert all(g == e or abs(g - e) <= abs(e) * 2 ** -10 for g, e in zip(got[y][x], expected)), \
                (path.name, x, y, got[y][x], expected)
    return image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--writer", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    root = args.work_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    for name in ("tiny_none.exr", "tiny_zip.exr", "big_none.exr", "big_zip.exr"):
        (root / name).unlink(missing_ok=True)
    subprocess.run([str(args.writer.resolve()), str(root)], check=True, timeout=60)
    check(root / "tiny_none.exr", *tiny(), "NONE")
    check(root / "tiny_zip.exr", *tiny(), "ZIP")
    check(root / "big_none.exr", *big(), "NONE")
    zipped = check(root / "big_zip.exr", *big(), "ZIP")
    # The large image's blocks are compressed, and smaller than without.
    assert (root / "big_zip.exr").stat().st_size < (root / "big_none.exr").stat().st_size
    assert len(zipped["offsets"]) == 3
    print("OpenEXR writer read back: sizes, channels, line order, ZIP and NONE passed")


if __name__ == "__main__":
    main()
