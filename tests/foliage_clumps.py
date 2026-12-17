"""Foliage clumps in LIGHT: each foliage_clump's leaves by the leaf rule as shadow-only triangles on
fine lightmaps, a soft ball on coarse ones and in the light grid, -foliagesamplesize, -nofoliagegrid,
-nofoliageshadows and _foliage_rule. SPDX-License-Identifier: GPL-3.0-or-later."""
import argparse
import math
from pathlib import Path
import re
import shutil
import struct
import time

import exr
from fixtures import box, create_fixture
from integration import Bsp, run
import linear_light
import sun_share

# A room roofed with sky, lit by a sun straight down and a little of the sky's light, with two clumps
# over its floor: a large, thin one and a small, dense one. A clump left out for its radius.
X, Y, TOP = 384, 192, 288
CLUMPS = [((-192, 0, 144), 48, 1.5), ((192, 0, 112), 32, 3.0)]
SKY = ("textures/q3mapx/sunsky\n{\n    q3map_lightimage textures/q3mapx/checker.tga\n    surfaceparm sky\n"
       "    surfaceparm noimpact\n    surfaceparm nolightmap\n    q3map_sun 1 1 1 200 0 90\n"
       "    q3map_skyLight 20 3\n    skyparms - 512 -\n}\n")
IGNORED_KEYS = rb'^"(_q3map2_cmdline|_compiled_from|_compiled_with)" "[^"\n]*"\n'
CLUMP_ENTITY = re.compile(rb'\{\n"classname" "foliage_clump"\n[^}]*\}\n')


def clump_entity(middle, radius, density):
    return ('{\n"classname" "foliage_clump"\n"origin" "%g %g %g"\n"radius" "%g"\n"density" "%g"\n}\n'
            % (*middle, radius, density))


def create(directory, clumps=CLUMPS, bad=True, extra=""):
    shutil.rmtree(directory, ignore_errors=True)
    source = create_fixture(directory, game_directory="base", patch=False)
    shader = directory / "base/scripts/q3mapx_tests.shader"
    shader.write_text(shader.read_text(encoding="utf-8") + SKY, encoding="utf-8")
    brushes = [((-X - 16, -Y - 16, -16), (X + 16, Y + 16, 0), "q3mapx/stone"),
               ((-X - 16, -Y - 16, TOP), (X + 16, Y + 16, TOP + 16), "q3mapx/sunsky"),
               ((-X - 16, -Y - 16, 0), (-X, Y + 16, TOP), "q3mapx/stone"),
               ((X, -Y - 16, 0), (X + 16, Y + 16, TOP), "q3mapx/stone"),
               ((-X, -Y - 16, 0), (X, -Y, TOP), "q3mapx/stone"),
               ((-X, Y, 0), (X, Y + 16, TOP), "q3mapx/stone")]
    text = '{\n"classname" "worldspawn"\n"gridsize" "32 32 32"\n'
    text += "".join(box(lo, hi, texture) for lo, hi, texture in brushes) + "}\n"
    text += '{\n"classname" "info_player_deathmatch"\n"origin" "0 150 32"\n}\n'
    text += "".join(clump_entity(*clump) for clump in clumps)
    if bad:
        text += clump_entity((0, 120, 200), 0, 1)
    source.write_text(text + extra, encoding="utf-8")
    return source


class Floor:
    """The floor's light at world points (x, y, 0), read once from the BSP and the pages beside it."""

    def __init__(self, path, page_offset=0):
        bsp = Bsp(path)
        verts, indices = bsp.lump(10), bsp.lump(11)
        self.triangles = []
        for s in sun_share.surfaces(path):
            kind, first_vert, first_index, num_indices, page = s[2], s[3], s[5], s[6], s[7]
            if kind not in (1, 3) or page < 0:
                continue
            for t in range(first_index, first_index + num_indices, 3):
                tri = [struct.unpack_from("<3f2f2f3f", verts, 44 * (first_vert + struct.unpack_from("<i", indices, 4 * k)[0]))
                       for k in (t, t + 1, t + 2)]
                if all(abs(v[2]) < 0.01 and v[9] > 0.99 for v in tri):
                    self.triangles.append((page, tri))
        self.pages = linear_light.decoded(linear_light.beside(path))
        self.page_offset = page_offset

    def at(self, x, y):
        for page, tri in self.triangles:
            (ax, ay), (bx, by), (cx, cy) = [(v[0], v[1]) for v in tri]
            den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(den) < 1e-6:
                continue
            w0 = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / den
            w1 = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / den
            w2 = 1 - w0 - w1
            if min(w0, w1, w2) < -1e-4:
                continue
            u = w0 * tri[0][5] + w1 * tri[1][5] + w2 * tri[2][5]
            v = w0 * tri[0][6] + w1 * tri[1][6] + w2 * tri[2][6]
            value = linear_light.pixel(self.pages[page + self.page_offset], u, v)
            return sun_share.luminance(value) if self.page_offset == 0 else value[0]
        raise AssertionError(f"no floor lightmap at {x} {y}")

    def disk(self, middle, radius, step=4):
        """The light at points on a square grid inside a disk about (x, y)."""
        cx, cy = middle[0], middle[1]
        n = int(radius // step)
        return [self.at(cx + i * step, cy + j * step) for i in range(-n, n + 1) for j in range(-n, n + 1)
                if (i * step) ** 2 + (j * step) ** 2 <= radius * radius]


def grid_points(path):
    """[(x, y, z, ambient + directed luminance)] of the linear light grid."""
    bsp = Bsp(path)
    mins = struct.unpack_from("<3f", bsp.lump(7), 0)
    maxs = struct.unpack_from("<3f", bsp.lump(7), 12)
    size = 32
    lo = [size * math.ceil(m / size) for m in mins]
    counts = [int((size * math.floor(m / size) - l) / size) + 1 for m, l in zip(maxs, lo)]
    points = linear_light.grid16(path)
    assert len(points) == counts[0] * counts[1] * counts[2], (len(points), counts)
    result = []
    for i, p in enumerate(points):
        x, y, z = i % counts[0], i // counts[0] % counts[1], i // (counts[0] * counts[1])
        result.append((lo[0] + x * size, lo[1] + y * size, lo[2] + z * size,
                       sun_share.luminance(p[0:3]) + sun_share.luminance(p[3:6])))
    return result


def entities_without_clumps(path):
    return CLUMP_ENTITY.sub(b"", re.sub(IGNORED_KEYS, b"", Bsp(path).lump(0), flags=re.M))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    exe, root = args.compiler.resolve(), args.work_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)

    def bake(name, light_options=(), sample=4, game="grapple", **create_options):
        directory = root / name
        source = create(directory, **create_options)
        common = ["-game", game, "-fs_basepath", directory, "-fs_basegame", "base", "-threads", 4]
        run(exe, [*common, "-meta", "-samplesize", sample, source], directory, "bsp")
        run(exe, [*common, "-vis", "-fast", source], directory, "vis")
        start = time.perf_counter()
        run(exe, [*common, "-light", "-fast", "-samplesize", sample, *light_options, source], directory, "light", timeout=600)
        return source.with_suffix(".bsp"), time.perf_counter() - start

    fine, _ = bake("fine")
    coarse, _ = bake("coarse", sample=16)
    balls4, _ = bake("balls-4", ["-foliagesamplesize", 0])
    log = (root / "fine/light.log").read_text(encoding="utf-8")
    assert "foliage_clump at (0 120 200): radius 0 and density 1 must be above 0; left out" in log, log[-3000:]
    assert "2 foliage clumps" in log, log[-3000:]
    assert sun_share.worldspawn(fine)["_foliage_rule"] == "1"
    assert sun_share.worldspawn(coarse)["_foliage_rule"] == "1"
    # -onlyents keeps the record: the light kept is still the BSP's.
    run(exe, ["-game", "grapple", "-fs_basepath", root / "coarse", "-onlyents", root / "coarse/base/maps/fixture.map"],
        root / "coarse", "onlyents")
    assert sun_share.worldspawn(coarse)["_foliage_rule"] == "1"

    floors = {"fine": Floor(fine), "coarse": Floor(coarse), "balls-4": Floor(balls4)}
    open_light = floors["fine"].at(0, -120)
    assert open_light > 0.1, open_light
    for name, floor in floors.items():
        assert abs(floor.at(0, -120) / open_light - 1) < 0.02, (name, floor.at(0, -120), open_light)

    for middle, radius, density in CLUMPS:
        # The sun is straight overhead: each clump's shadow is a disk under it, a little wider than the ball.
        core = {name: floor.disk(middle, radius / 2) for name, floor in floors.items()}
        shadow = {name: floor.disk(middle, radius + 16) for name, floor in floors.items()}
        means = {name: sum(values) / len(values) for name, values in shadow.items()}
        spread = {name: (max(values) - min(values)) / open_light for name, values in core.items()}
        print(f"clump r {radius} d {density}: mean under it as a share of open floor "
              + ", ".join(f"{name} {mean / open_light:.3f}" for name, mean in means.items())
              + "; spread in its core " + ", ".join(f"{name} {s:.3f}" for name, s in spread.items()))
        # Leaves: darker than open floor, and dappled: lit gaps beside deep shadow.
        assert means["fine"] < 0.85 * open_light, means
        assert spread["fine"] > 0.5, spread
        assert max(core["fine"]) > 0.6 * open_light and min(core["fine"]) < 0.35 * open_light, core["fine"]
        # The ball: smooth over its core at either sample size (at 16 units a luxel's middle can be
        # 24 units from the clump's, where the ball is thinner).
        assert spread["coarse"] < 0.2 and spread["balls-4"] < 0.1, spread
        # The same mean light within a tenth.
        assert abs(means["coarse"] / means["fine"] - 1) < 0.1, means
        assert abs(means["balls-4"] / means["fine"] - 1) < 0.1, means

    # The light grid: points inside a ball darker, none brighter (the sky's light reaches every point
    # through some ball at a slant); not with -nofoliagegrid.
    nogrid, _ = bake("nofoliagegrid", ["-nofoliagegrid"])
    with_balls, without_balls = grid_points(fine), grid_points(nogrid)
    inside = darker = 0
    for (x, y, z, light), (*_, plain) in zip(with_balls, without_balls):
        near = [math.dist((x, y, z), middle) - radius for middle, radius, _ in CLUMPS]
        if any(d < -8 for d in near):
            inside += 1
            darker += light < 0.9 * plain
        assert light <= plain * 1.001 + 1e-4, (x, y, z, light, plain)
    assert inside >= 8 and darker == inside, (inside, darker)
    # The lightmaps are the same with or without the grid's balls.
    assert linear_light.beside(nogrid) == linear_light.beside(fine)

    # -nofoliageshadows: as the map without the clumps, apart from the clump entities; no _foliage_rule.
    none, _ = bake("none", ["-nofoliageshadows"])
    removed, _ = bake("removed", clumps=[], bad=False)
    assert "_foliage_rule" not in sun_share.worldspawn(none) and "_foliage_rule" not in sun_share.worldspawn(removed)
    assert entities_without_clumps(none) == entities_without_clumps(removed)
    assert [Bsp(none).lump(n) for n in range(1, 17)] == [Bsp(removed).lump(n) for n in range(1, 17)]
    assert linear_light.beside(none) == linear_light.beside(removed)
    # Only the bad clump: nothing baked, no _foliage_rule.
    bad_only, _ = bake("bad-only", clumps=[])
    assert "_foliage_rule" not in sun_share.worldspawn(bad_only)
    assert linear_light.beside(bad_only) == linear_light.beside(removed)

    # Dirt ignores leaves and balls: the dirt alone, with and without the clumps, is the same.
    dirt, _ = bake("dirt", ["-dirtdebug"])
    dirt_removed, _ = bake("dirt-removed", ["-dirtdebug"], clumps=[], bad=False)
    assert linear_light.beside(dirt) == linear_light.beside(dirt_removed)
    dirt16, _ = bake("dirt-16", ["-dirtdebug"], sample=16)
    dirt16_removed, _ = bake("dirt-16-removed", ["-dirtdebug"], sample=16, clumps=[], bad=False)
    assert linear_light.beside(dirt16) == linear_light.beside(dirt16_removed)

    # The sun's share: a leaf's shadow lowers it where the sun is blocked, as any shadow does.
    shares = Floor(fine, page_offset=2)
    open_share = shares.at(0, -120)
    for middle, radius, _ in CLUMPS:
        under = shares.disk(middle, radius / 2)
        assert open_share > 200 and min(under) < open_share - 100, (open_share, min(under))
        assert sum(under) / len(under) < open_share - 20, (open_share, sum(under) / len(under))

    # The same inputs give the same output.
    again, _ = bake("again")
    assert [Bsp(again).lump(n) for n in range(17)] == [Bsp(fine).lump(n) for n in range(17)]
    assert linear_light.beside(again) == linear_light.beside(fine)

    # Other games: the same clumps under quake3, with 8 bit pages inside the BSP.
    q3, _ = bake("quake3", ["-lightmapsize", 128], sample=4, game="quake3")
    assert sun_share.worldspawn(q3)["_foliage_rule"] == "1"

    # Cost: a hundred clumps.
    many = [((-336 + 72 * (i % 10), -150 + 32 * (i // 10), 96 + 16 * (i % 3)), 40 + 4 * (i % 4), 3.0)
            for i in range(100)]
    _, seconds_many = bake("many", clumps=many, bad=False)
    _, seconds_bare = bake("many-removed", clumps=[], bad=False)
    many_log = (root / "many/light.log").read_text(encoding="utf-8")
    leaves = re.search(r"100 foliage clumps \((\d+) leaves\)", many_log)
    assert leaves, many_log[-3000:]
    print(f"100 clumps, {leaves.group(1)} leaves: LIGHT {seconds_many:.1f} s, {seconds_bare:.1f} s without them")
    print("foliage clumps passed")


if __name__ == "__main__":
    main()
