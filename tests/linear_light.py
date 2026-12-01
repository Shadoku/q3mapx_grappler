"""Linear, high-range baked light (-linearlight, the grapple default): the OpenEXR light pages beside
the map, the 16 byte light grid, the linear sun's share and _light_format.
SPDX-License-Identifier: GPL-3.0-or-later."""
import argparse
from pathlib import Path
import re
import struct
import subprocess

import exr
import sun_share
from integration import Bsp, run

BRIGHT = '{\n"classname" "light"\n"origin" "-370 0 24"\n"light" "3000"\n}\n'
IGNORED = ["-gamma", 2, "-exposure", 100, "-compensate", 2, "-contrast", 30, "-saturation", 0.5, "-sRGBlight"]


def create(directory, sun=True, sky=True):
    """The sun's share room with one more light, bright and close to the -x wall and the floor."""
    source = sun_share.create(directory, sun, sky)
    source.write_text(source.read_text(encoding="utf-8") + BRIGHT, encoding="utf-8")
    return source


def beside(path):
    """The pages beside a BSP, maps/<map>/lm_NNNN.*, one file to each index from 0, in order:
    [(extension, bytes)]."""
    files = sorted(path.with_suffix("").glob("lm_*.*")) if path.with_suffix("").is_dir() else []
    names = [f.name for f in files]
    assert [int(n[3:7]) for n in names] == list(range(len(names))), names
    return [(f.suffix, f.read_bytes()) for f in files]


def tga(data):
    """An uncompressed 24 bit TGA as (width, height, RGB rows top down)."""
    width, height = struct.unpack_from("<HH", data, 12)
    assert data[2] == 2 and data[16] == 24 and not data[17] & 0x20
    rows = []
    for r in reversed(range(height)):
        line = data[18 + r * width * 3:18 + (r + 1) * width * 3]
        rows.append([(line[x * 3 + 2], line[x * 3 + 1], line[x * 3]) for x in range(width)])
    return width, height, rows


def internal(path):
    """The 128 pixel pages in the lightmap lump as (width, height, RGB rows top down)."""
    data, size = Bsp(path).lump(14), 128 * 128 * 3
    return [(128, 128, [[tuple(data[o + (y * 128 + x) * 3:o + (y * 128 + x) * 3 + 3]) for x in range(128)]
                        for y in range(128)]) for o in range(0, len(data), size)]


def decoded(pages):
    """Each page as (width, height, rows): an EXR's rows of floats, a TGA's of bytes."""
    result = []
    for suffix, data in pages:
        if suffix == ".exr":
            image = exr.read(data)
            result.append((image["width"], image["height"], exr.rgb_rows(image)))
        else:
            assert suffix == ".tga", suffix
            result.append(tga(data))
    return result


def grid8(path):
    data = Bsp(path).lump(15)
    assert len(data) % 8 == 0
    return [struct.unpack_from("<3B3B2B", data, o) for o in range(0, len(data), 8)]


def grid16(path):
    data = Bsp(path).lump(15)
    assert len(data) % 16 == 0
    return [struct.unpack_from("<3e3e4B", data, o) for o in range(0, len(data), 16)]


def pixel(page, u, v):
    width, height, rows = page
    return rows[min(int(v * height), height - 1)][min(int(u * width), width - 1)]


def lum(rgb):
    return sun_share.luminance(rgb)


def compare_luxels(floats, bytes_, label):
    """Luxel for luxel: under 255 the float times 255 rounds to within 1 of the byte; at 255 it is at
    least 1. The 8 bit path holds a brighter colour at 255 by scaling it down, and the scaling's float
    rounding can store 254 for 255: those luxels are told by their float, and their bytes must be the
    colour so scaled. Returns the brightest float and how many luxels the bytes held."""
    assert (floats[0], floats[1]) == (bytes_[0], bytes_[1]), label
    brightest, clamped = 0.0, 0
    for frow, brow in zip(floats[2], bytes_[2]):
        for f, b in zip(frow, brow):
            brightest = max(brightest, *f)
            held = max(f) > 1.0 + 2 ** -9
            if max(b) < 255 and not held:
                assert all(abs(round(fc * 255) - bc) <= 1 for fc, bc in zip(f, b)), (label, f, b)
            else:
                clamped += 1
                assert max(f) >= 1.0 - 1 / 255 and max(b) >= 254, (label, f, b)
                assert all(abs(fc / max(f) * 255 - bc) <= 1.5 for fc, bc in zip(f, b)), (label, f, b)
    return brightest, clamped


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    exe, root = args.compiler.resolve(), args.work_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)

    def bake(name, light_options, game="grapple", sun=True, sky=True, bsp_options=()):
        directory = root / name
        source = create(directory, sun, sky)
        common = ["-game", game, "-fs_basepath", directory, "-fs_basegame", "base", "-threads", 2]
        run(exe, [*common, "-meta", *bsp_options, source], directory, "bsp")
        run(exe, [*common, "-vis", "-fast", "-saveprt", source], directory, "vis")
        run(exe, [*common, "-light", "-fast", *light_options, source], directory, "light")
        return source.with_suffix(".bsp")

    # The grapple default: _light_format, no lightmap lump, light pages as OpenEXR in the page order.
    linear = bake("linear", [])
    keys = sun_share.worldspawn(linear)
    assert keys["_light_format"] == "linear" and keys["_lightmap_pages"] == "light deluxe sun", keys
    assert not Bsp(linear).lump(14)
    pages = beside(linear)
    assert pages and len(pages) % 3 == 0
    assert [p[0] for p in pages] == [".exr", ".tga", ".tga"] * (len(pages) // 3), [p[0] for p in pages]
    for suffix, data in pages[0::3]:
        image = exr.read(data)
        assert (image["width"], image["height"]) == (1024, 1024)
        assert [c[:2] for c in image["channels"]] == [("B", 1), ("G", 1), ("R", 1)]
        assert image["line_order"] == 0 and image["compression"] == "ZIP"
        assert image["data_window"] == image["display_window"] == (0, 0, 1023, 1023)

    # -nolinearlight: what the profile wrote before, in the same layout; luxel for luxel the same light.
    bytes_bsp = bake("bytes", ["-nolinearlight"])
    assert "_light_format" not in sun_share.worldspawn(bytes_bsp)
    lin_lumps, byte_lumps = sun_share.comparable(linear), sun_share.comparable(bytes_bsp)
    assert lin_lumps[1:15] == byte_lumps[1:15] and lin_lumps[16] == byte_lumps[16], "layout changed"
    byte_pages = beside(bytes_bsp)
    assert [p[0] for p in byte_pages] == [".tga"] * len(pages)
    assert pages[1::3] == byte_pages[1::3], "deluxe pages changed"
    lin_decoded, byte_decoded = decoded(pages), decoded(byte_pages)
    brightest, clamped = 0.0, 0
    for n in range(0, len(pages), 3):
        b, c = compare_luxels(lin_decoded[n], byte_decoded[n], f"page {n}")
        brightest, clamped = max(brightest, b), clamped + c
    assert clamped > 0 and brightest > 3.0, (clamped, brightest)

    # The grid: 16 bytes a point, as many points; the direction as before, the light within rounding.
    g16, g8 = grid16(linear), grid8(bytes_bsp)
    assert len(g16) == len(g8) > 0
    over = 0
    for p16, p8 in zip(g16, g8):
        assert p16[6:8] == p8[6:8] and p16[8:] == (0, 0), (p16, p8)
        for f, b in ((p16[0:3], p8[0:3]), (p16[3:6], p8[3:6])):  # ambient, directed: each held alone
            assert min(f) >= 0
            if max(f) > 1.0 + 2 ** -9:
                over += 1
                assert all(abs(fc / max(f) * 255 - bc) <= 1.5 for fc, bc in zip(f, b)), (p16, p8)
            else:
                assert all(abs(round(fc * 255) - bc) <= 1 for fc, bc in zip(f, b)), (p16, p8)
    assert over > 0, "no grid point brighter than the old limit"

    # The sun's share on linear light: high in the sun, none in its shadow, and where the bright light
    # holds the old share at 0 it is 1 - N / L from bakes with the sun only and with neither.
    sun_only = bake("sun-only", ["-sunonly"], sky=False)
    neither = bake("neither", ["-sunonly"], sun=False, sky=False)
    lin_decoded = {p: decoded(beside(p)) for p in (linear, sun_only, neither)}
    old = decoded(byte_pages)

    def share(path, point, pages_=None):
        page, u, v = sun_share.luxel(path, point)
        return pixel((pages_ or lin_decoded[path])[page + 2], u, v)[0]

    assert share(linear, (90, 0)) > 230, share(linear, (90, 0))
    assert share(linear, (90, 120)) > 230, share(linear, (90, 120))
    assert share(linear, (-56, 0)) <= 2 and share(linear, (-56, -100)) <= 2
    assert share(linear, (250, 0)) <= 2, share(linear, (250, 0))
    for point in ((-320, 0), (-280, 0), (-300, 60)):
        stored = {}
        for name, path in (("full", linear), ("sun", sun_only), ("none", neither)):
            page, u, v = sun_share.luxel(path, point)
            stored[name] = lum(pixel(lin_decoded[path][page], u, v))
        expected = 255 * (stored["sun"] - stored["none"]) / stored["full"]
        got, before = share(linear, point), share(bytes_bsp, point, old)
        assert before <= 2 and 3 < got and abs(got - expected) <= 2, (point, got, before, expected, stored)

    # Pages of the game's old size are beside the map too; the BSP holds none.
    small = ["-samplesize", 16, "-lightmapsize", 128]
    small_lin = bake("small-linear", small, bsp_options=["-samplesize", 16])
    small_byte = bake("small-bytes", [*small, "-linearlight", "-nolinearlight"], bsp_options=["-samplesize", 16])
    assert not Bsp(small_lin).lump(14) and Bsp(small_byte).lump(14) and not beside(small_byte)
    small_pages = beside(small_lin)
    assert [p[0] for p in small_pages] == [".exr", ".tga", ".tga"] * (len(small_pages) // 3)
    inner = internal(small_byte)
    assert len(inner) == len(small_pages)
    small_decoded = decoded(small_pages)
    assert small_decoded[1::3] == inner[1::3]
    for n in range(0, len(inner), 3):
        assert small_decoded[n][:2] == (128, 128)
        compare_luxels(small_decoded[n], inner[n], f"small page {n}")
    assert sun_share.comparable(small_lin)[13] == sun_share.comparable(small_byte)[13]

    # The same inputs give the same lumps and pages; an option that is ignored changes nothing.
    again = bake("again", [])
    assert sun_share.comparable(again) == sun_share.comparable(linear) and beside(again) == beside(linear)
    ignored = bake("ignored", IGNORED)
    assert sun_share.comparable(ignored) == sun_share.comparable(linear) and beside(ignored) == beside(linear)
    log = (root / "ignored/light.log").read_text(encoding="utf-8")
    for word in ("gamma", "exposure", "compensation", "contrast", "saturation", "sRGB"):
        assert re.search(rf"Linear light: .*{word}.* is ignored", log), word

    # Other games: off unless asked; -linearlight gives OpenEXR pages beside the map for Quake III too.
    q3 = bake("q3", [], game="quake3")
    assert "_light_format" not in sun_share.worldspawn(q3) and Bsp(q3).lump(14) and not beside(q3)
    q3_linear = bake("q3-linear", ["-linearlight"], game="quake3")
    assert sun_share.worldspawn(q3_linear)["_light_format"] == "linear" and not Bsp(q3_linear).lump(14)
    assert [p[0] for p in beside(q3_linear)] == [".exr"] * len(internal(q3))
    assert len(Bsp(q3_linear).lump(15)) == 2 * len(Bsp(q3).lump(15))

    # Later stages read the linear BSP back: bounces, VIS again, -onlyents and -info keep its grid.
    bounced = bake("bounce", ["-bounce", 1])
    assert sun_share.worldspawn(bounced)["_light_format"] == "linear"
    assert [p[0] for p in beside(bounced)][0::3] == [".exr"] * (len(beside(bounced)) // 3)
    assert len(Bsp(bounced).lump(15)) == 16 * len(grid8(bytes_bsp))
    directory = root / "linear"
    source = directory / "base/maps/fixture.map"
    grid = Bsp(linear).lump(15)
    common = ["-game", "grapple", "-fs_basepath", directory, "-threads", 2]
    run(exe, [*common, "-vis", "-fast", source], directory, "vis-again")
    assert Bsp(linear).lump(15) == grid and sun_share.worldspawn(linear)["_light_format"] == "linear"
    pages = sun_share.worldspawn(linear)["_lightmap_pages"]
    run(exe, [*common, "-onlyents", source], directory, "onlyents")
    assert Bsp(linear).lump(15) == grid and sun_share.worldspawn(linear)["_light_format"] == "linear"
    # The pages are still the BSP's: -onlyents keeps the record of their kinds.
    assert sun_share.worldspawn(linear).get("_lightmap_pages") == pages, sun_share.worldspawn(linear)
    run(exe, [*common, "-info", linear], directory, "info")
    info = (directory / "info.log").read_text(encoding="utf-8")
    assert re.search(rf"{len(g16)} lightgrid\s+{len(grid)}", info), info
    inspected = subprocess.run([str(exe), "-inspect", "-json", "-game", "grapple", str(linear)],
                               capture_output=True, timeout=30, check=True).stdout.decode()
    assert re.search(r'"name": "lightgrid",[^}]*"record_bytes": 16,[^}]*"records": %d' % len(g16), inspected), inspected
    # Commands that read 8 bit lightmaps or grid points refuse a linear BSP and change nothing.
    before = linear.read_bytes()
    for label, command in (("export", ["-export", linear]), ("import", ["-import", linear]),
                           ("json", ["-json", linear]), ("ase", ["-convert", "-format", "ase", linear]),
                           ("to-quake3", ["-convert", "-format", "quake3", linear]),
                           ("evidence", ["-bsp-evidence", "-lighting", linear]),
                           ("merge", ["-mergebsp", linear, bytes_bsp])):
        result = subprocess.run([str(exe), *map(str, common), *map(str, command)], cwd=directory,
                                capture_output=True, timeout=60)
        output = result.stdout.decode(errors="replace") + result.stderr.decode(errors="replace")
        assert result.returncode != 0 and "linear light" in output.lower(), (label, output[-2000:])
    assert linear.read_bytes() == before
    print("linear light pages, grid, sun's share, _light_format and later stages passed")


if __name__ == "__main__":
    main()
