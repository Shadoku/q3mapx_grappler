"""The sun's share pages and _lightmap_pages. SPDX-License-Identifier: GPL-3.0-or-later."""
import argparse
from pathlib import Path
import re
import shutil
import struct

from fixtures import box, create_fixture
from integration import Bsp, run

SUN = "    q3map_sun 1 0.9 0.8 150 0 50\n"
SKY = "    q3map_skyLight 60 3\n"
IGNORED_KEYS = rb'^"(_q3map2_cmdline|_compiled_from|_compiled_with|_lightmap_pages)" "[^"\n]*"\n'


def create(directory, sun=True, sky=True):
    """A room roofed with sky, lit by a sun from +x at 50 degrees, the sky's light and a light near
    the -x wall. A low wall across the middle throws the sun's shadow on the floor at -97 < x < -16;
    the +x wall shades x > 169."""
    shutil.rmtree(directory, ignore_errors=True)
    source = create_fixture(directory, game_directory="base", patch=False)
    shader = directory / "base/scripts/q3mapx_tests.shader"
    shader.write_text(shader.read_text(encoding="utf-8") + "textures/q3mapx/sunsky\n{\n"
                      "    q3map_lightimage textures/q3mapx/checker.tga\n    surfaceparm sky\n"
                      "    surfaceparm noimpact\n    surfaceparm nolightmap\n"
                      + (SUN if sun else "") + (SKY if sky else "") + "    skyparms - 512 -\n}\n",
                      encoding="utf-8")
    x, y, top = 384, 192, 256
    brushes = [((-x - 16, -y - 16, -16), (x + 16, y + 16, 0), "q3mapx/stone"),
               ((-x - 16, -y - 16, top), (x + 16, y + 16, top + 16), "q3mapx/sunsky"),
               ((-x - 16, -y - 16, 0), (-x, y + 16, top), "q3mapx/stone"),
               ((x, -y - 16, 0), (x + 16, y + 16, top), "q3mapx/stone"),
               ((-x, -y - 16, 0), (x, -y, top), "q3mapx/stone"),
               ((-x, y, 0), (x, y + 16, top), "q3mapx/stone"),
               ((-16, -y, 0), (16, y, 96), "q3mapx/stone")]
    text = '{\n"classname" "worldspawn"\n' + "".join(box(lo, hi, texture) for lo, hi, texture in brushes) + "}\n"
    text += '{\n"classname" "info_player_deathmatch"\n"origin" "100 100 32"\n}\n'
    text += '{\n"classname" "light"\n"origin" "-300 0 160"\n"light" "250"\n}\n'
    source.write_text(text, encoding="utf-8")
    return source


def worldspawn(path):
    entities = Bsp(path).lump(0)
    first = entities[:entities.index(b"}")]
    return {k.decode(): v.decode() for k, v in re.findall(rb'^"([^"\n]*)" "([^"\n]*)"$', first, re.M)}


def comparable(path):
    """Every lump, with the keys that record arguments, inputs and page kinds taken out of the entities."""
    bsp = Bsp(path)
    return [re.sub(IGNORED_KEYS, b"", bsp.lump(0), flags=re.M), *(bsp.lump(n) for n in range(1, 17))]


def external(path):
    """The external pages beside a BSP, in order, each as (width, height, RGB rows top down)."""
    pages = []
    for page in sorted(path.with_suffix("").glob("lm_*.tga")):
        data = page.read_bytes()
        width, height = struct.unpack_from("<HH", data, 12)
        assert data[2] == 2 and data[16] == 24 and not data[17] & 0x20, page
        bgr = b"".join(data[18 + r * width * 3:18 + (r + 1) * width * 3] for r in reversed(range(height)))
        rgb = bytearray(bgr)
        rgb[0::3], rgb[2::3] = bgr[2::3], bgr[0::3]
        pages.append((width, height, bytes(rgb)))
    return pages


def internal(path):
    data = Bsp(path).lump(14)
    size = 128 * 128 * 3
    assert len(data) % size == 0
    return [(128, 128, data[o:o + size]) for o in range(0, len(data), size)]


def pages_of(path):
    return internal(path) or external(path)


def surfaces(path):
    data = Bsp(path).lump(13)
    return [struct.unpack_from("<7i4i", data, o) for o in range(0, len(data), 104)]


def lightmap_indices(path):
    return [s[7] for s in surfaces(path) if s[7] >= 0]


def luxel(path, point):
    """The page and pixel the floor's lightmap gives the world point (x, y, 0)."""
    bsp = Bsp(path)
    verts, indices = bsp.lump(10), bsp.lump(11)
    for s in surfaces(path):
        kind, first_vert, first_index, num_indices, page = s[2], s[3], s[5], s[6], s[7]
        if kind not in (1, 3) or page < 0:
            continue
        for t in range(first_index, first_index + num_indices, 3):
            tri = [struct.unpack_from("<3f2f2f3f", verts, 44 * (first_vert + struct.unpack_from("<i", indices, 4 * k)[0]))
                   for k in (t, t + 1, t + 2)]
            if any(abs(v[2]) > 0.01 or v[9] < 0.99 for v in tri):
                continue
            (ax, ay), (bx, by), (cx, cy) = [(v[0], v[1]) for v in tri]
            den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(den) < 1e-6:
                continue
            w0 = ((by - cy) * (point[0] - cx) + (cx - bx) * (point[1] - cy)) / den
            w1 = ((cy - ay) * (point[0] - cx) + (ax - cx) * (point[1] - cy)) / den
            w2 = 1 - w0 - w1
            if min(w0, w1, w2) < -1e-4:
                continue
            u = w0 * tri[0][5] + w1 * tri[1][5] + w2 * tri[2][5]
            v = w0 * tri[0][6] + w1 * tri[1][6] + w2 * tri[2][6]
            return page, u, v
    raise AssertionError(f"no floor lightmap at {point}")


def pixel(pages, page, u, v):
    width, height, data = pages[page]
    x, y = min(int(u * width), width - 1), min(int(v * height), height - 1)
    return data[(y * width + x) * 3:(y * width + x) * 3 + 3]


def luminance(rgb):
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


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
        run(exe, [*common, "-vis", "-fast", source], directory, "vis")
        # The share of 8 bit stored light; tests/linear_light.py has the share on linear light.
        linear = ["-nolinearlight"] if game == "grapple" else []
        run(exe, [*common, "-light", "-fast", *linear, *light_options, source], directory, "light")
        return source.with_suffix(".bsp")

    # The grapple defaults (8 bit light): light, deluxe and sun pages beside the map; indices count light pages.
    full = bake("full", [])
    assert worldspawn(full)["_lightmap_pages"] == "light deluxe sun"
    on = external(full)
    assert len(on) % 3 == 0 and on, len(on)
    assert all(i % 3 == 0 for i in lightmap_indices(full)), lightmap_indices(full)
    for width, height, data in on[2::3]:
        assert all(data[i] == data[i + 1] == data[i + 2] for i in range(0, len(data), 3)), "share not grey"

    # -nosunshare: Quake III's output for the same options, apart from the recorded keys.
    off = bake("off", ["-nosunshare"])
    quake3 = bake("quake3", ["-deluxe", "-dirty", "-samplesize", 4, "-lightmapsize", 1024],
                  game="quake3", bsp_options=["-samplesize", 4])
    assert comparable(off) == comparable(quake3)
    assert external(off) == external(quake3)
    assert worldspawn(off)["_lightmap_pages"] == "light deluxe"
    assert "_lightmap_pages" not in worldspawn(quake3)
    # With the share the light and deluxe pages are the same; only the numbering moves.
    off_pages = external(off)
    assert on[0::3] == off_pages[0::2] and on[1::3] == off_pages[1::2]
    assert [i // 3 for i in lightmap_indices(full)] == [i // 2 for i in lightmap_indices(off)]
    assert comparable(full)[1:13] == comparable(off)[1:13] and comparable(full)[14:] == comparable(off)[14:]

    # Pages inside the BSP: the same, 128 pixel pages in the lightmap lump.
    small = ["-samplesize", 16, "-lightmapsize", 128]
    small_on = bake("small-on", small, bsp_options=["-samplesize", 16])
    small_off = bake("small-off", [*small, "-sunshare", "-nosunshare"], bsp_options=["-samplesize", 16])
    small_q3 = bake("small-q3", ["-deluxe", "-dirty", *small], game="quake3", bsp_options=["-samplesize", 16])
    assert not external(small_on) and not external(small_off)
    assert comparable(small_off) == comparable(small_q3)
    assert worldspawn(small_off)["_lightmap_pages"] == "light deluxe"
    inner_on, inner_off = internal(small_on), internal(small_off)
    assert len(inner_on) % 3 == 0 and len(inner_on) // 3 == len(inner_off) // 2
    assert inner_on[0::3] == inner_off[0::2] and inner_on[1::3] == inner_off[1::2]
    assert [i // 3 for i in lightmap_indices(small_on)] == [i // 2 for i in lightmap_indices(small_off)]

    # The share: high in the sun patch, none in its shadow, and between where the other light is strong;
    # there it is 1 - N / L, checked against bakes with the sun only and with neither sun nor sky.
    sun_only = bake("sun-only", ["-sunonly"], sky=False)
    neither = bake("neither", ["-sunonly"], sun=False, sky=False)
    for path, pages in ((full, on), (small_on, inner_on)):
        def share(point):
            page, u, v = luxel(path, point)
            return pixel(pages, page + 2, u, v)[0]
        assert share((90, 0)) > 230, share((90, 0))
        assert share((90, 120)) > 230, share((90, 120))
        assert share((-56, 0)) <= 2, share((-56, 0))
        assert share((-56, -100)) <= 2, share((-56, -100))
        assert share((250, 0)) <= 2, share((250, 0))
    for point in ((-300, 0), (-250, 60), (-200, 0)):
        stored = {}
        for name, path in (("full", full), ("sun", sun_only), ("none", neither)):
            page, u, v = luxel(path, point)
            stored[name] = luminance(pixel(external(path), page, u, v))
        expected = 255 * (stored["sun"] - stored["none"]) / stored["full"]
        page, u, v = luxel(full, point)
        got = pixel(on, page + 2, u, v)[0]
        assert 20 < got < 235 and abs(got - expected) <= 4, (point, got, expected, stored)

    # A map with the sky's light and no sun: no share pages.
    no_sun = bake("no-sun", [], sun=False)
    assert worldspawn(no_sun)["_lightmap_pages"] == "light deluxe"
    assert len(external(no_sun)) % 2 == 0 and all(i % 2 == 0 for i in lightmap_indices(no_sun))
    sky_off = bake("no-sun-off", ["-nosunshare"], sun=False)
    assert comparable(no_sun) == comparable(sky_off) and external(no_sun) == external(sky_off)

    # Other games: no key and no pages unless asked; with -sunshare and no deluxe, light and sun pages.
    q3_plain = bake("q3-plain", [], game="quake3")
    q3_share = bake("q3-share", ["-sunshare"], game="quake3")
    assert "_lightmap_pages" not in worldspawn(q3_plain)
    assert worldspawn(q3_share)["_lightmap_pages"] == "light sun"
    plain_pages, share_pages = internal(q3_plain), internal(q3_share)
    assert len(share_pages) == 2 * len(plain_pages) and share_pages[0::2] == plain_pages
    assert all(i % 2 == 0 for i in lightmap_indices(q3_share))
    assert [i // 2 for i in lightmap_indices(q3_share)] == lightmap_indices(q3_plain)
    nodeluxe = bake("nodeluxe", ["-nodeluxe"])
    assert worldspawn(nodeluxe)["_lightmap_pages"] == "light sun"
    assert len(external(nodeluxe)) % 2 == 0 and all(i % 2 == 0 for i in lightmap_indices(nodeluxe))

    # The same inputs give the same lumps and pages.
    again = bake("again", [])
    assert comparable(again) == comparable(full) and external(again) == on
    print("sun's share pages and _lightmap_pages passed")


if __name__ == "__main__":
    main()
