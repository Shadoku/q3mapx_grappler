"""Foliage clump markers in a misc_model: the BSP stage writes a foliage_clump entity per marker node
(an empty node whose name starts foliage_clump), placed through the node's hierarchy and the
misc_model's own transform, and LIGHT bakes them. SPDX-License-Identifier: GPL-3.0-or-later."""
import argparse
import json
import math
from pathlib import Path
import re
import shutil
import struct

from fixtures import box, create_fixture
from integration import Bsp, run
import sun_share

X, Y, TOP = 256, 256, 256
# A tetrahedron in the model's space (glTF: Y up), so that the vertices fix the misc_model's whole
# transform; the first marker sits on its first vertex.
TETRA = [(3.0, 5.0, 7.0), (11.0, 5.0, 7.0), (3.0, 13.0, 9.0), (5.0, 7.0, 15.0)]
TRIANGLES = [(0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0)]
# The parent of the tetrahedron and every marker: moved, turned 30 degrees about Y, scaled by 2.
ROOT = {"translation": [10.0, 20.0, -5.0], "rotation": [0.0, math.sin(math.radians(15)), 0.0, math.cos(math.radians(15))],
        "scale": [2.0, 2.0, 2.0]}
# A group under it: moved, turned 90 degrees about X, scaled by 1.5.
CROWN = {"translation": [1.0, 2.0, 3.0], "rotation": [math.sin(math.radians(45)), 0.0, 0.0, math.cos(math.radians(45))],
         "scale": [1.5, 1.5, 1.5]}
# The misc_model: moved, turned (pitch yaw roll) and scaled.
ORIGIN, ANGLES, SCALE = (40.0, -30.0, 64.0), (10.0, 35.0, -20.0), 1.5


def quaternion_matrix(q):
    x, y, z, w = q
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]


def node_matrix(node):
    """A glTF node's local transform as (3x3 linear part, translation): T * R * S."""
    r = quaternion_matrix(node.get("rotation", [0, 0, 0, 1]))
    s = node.get("scale", [1, 1, 1])
    return [[r[i][j] * s[j] for j in range(3)] for i in range(3)], list(node.get("translation", [0, 0, 0]))


def compose(a, b):
    """a after b, each (linear, translation)."""
    (la, ta), (lb, tb) = a, b
    linear = [[sum(la[i][k] * lb[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    return linear, [sum(la[i][k] * tb[k] for k in range(3)) + ta[i] for i in range(3)]


def apply(m, p):
    linear, t = m
    return [sum(linear[i][k] * p[k] for k in range(3)) + t[i] for i in range(3)]


def misc_model_matrix(origin, angles, scale):
    """The misc_model's transform as Quake reads it: Y up to Z up, scaled, then rolled, pitched and
    yawed, then moved."""
    pitch, yaw, roll = (math.radians(a) for a in angles)
    cx, sx, cy, sy, cz, sz = math.cos(roll), math.sin(roll), math.cos(pitch), math.sin(pitch), math.cos(yaw), math.sin(yaw)
    rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    rotation = compose((rz, [0, 0, 0]), compose((ry, [0, 0, 0]), (rx, [0, 0, 0])))[0]
    placed = ([[rotation[i][j] * scale[j] for j in range(3)] for i in range(3)], list(origin))
    up = ([[1, 0, 0], [0, 0, -1], [0, 1, 0]], [0, 0, 0])
    return compose(placed, up)


def markers():
    """[(name, local node, extras)] of the markers, all under CROWN but the first, under ROOT."""
    return [("foliage_clump_vertex", {"translation": list(TETRA[0]), "scale": [4.0, 4.0, 4.0]},
             {"density": 2.5, "color": [0.25, 0.5, 0.75]}),
            ("foliage_clump_plain", {"translation": [2.0, -1.0, 0.5], "scale": [6.0, 6.0, 6.0]}, None),
            ("foliage_clump_uneven", {"translation": [-3.0, 0.0, 2.0], "scale": [3.0, 5.0, 4.0]}, {"density": 3}),
            ("foliage_clump_zero", {"translation": [0.0, 4.0, 0.0], "scale": [5.0, 5.0, 5.0]}, {"density": 0})]


def write_glb(path):
    """A small GLB: ROOT holding the tetrahedron, the vertex marker, an empty node that is no marker
    and CROWN, which holds the other markers."""
    positions = b"".join(struct.pack("<3f", *p) for p in TETRA)
    indices = b"".join(struct.pack("<3H", *t) for t in TRIANGLES)
    indices += b"\0" * (-len(indices) % 4)
    binary = positions + indices
    nodes = [dict(ROOT, name="placed", children=[1, 2, 3, 4]),
             {"name": "body", "mesh": 0},
             {"name": "not_a_clump", "translation": [0.0, 1.0, 0.0]}]
    found = markers()
    first = found[0]
    nodes.append(dict(first[1], name=first[0], extras=first[2]))
    nodes.append(dict(CROWN, name="crown", children=list(range(5, 5 + len(found) - 1))))
    for name, node, extras in found[1:]:
        entry = dict(node, name=name)
        if extras is not None:
            entry["extras"] = extras
        nodes.append(entry)
    document = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": nodes,
        "materials": [{"name": "textures/q3mapx/stone"}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(positions)},
                        {"buffer": 0, "byteOffset": len(positions), "byteLength": 2 * 3 * len(TRIANGLES)}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(TETRA), "type": "VEC3",
                       "min": [min(p[i] for p in TETRA) for i in range(3)],
                       "max": [max(p[i] for p in TETRA) for i in range(3)]},
                      {"bufferView": 1, "componentType": 5123, "count": 3 * len(TRIANGLES), "type": "SCALAR"}]}
    text = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    chunks = struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(binary), 0x004E4942) + binary
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 12 + len(chunks)) + chunks)


def expected(origin, angles, scale):
    """{name: (origin, radius, axes, extras)} of the markers placed by a misc_model."""
    placed = compose(misc_model_matrix(origin, angles, scale), node_matrix(ROOT))
    result = {}
    for index, (name, node, extras) in enumerate(markers()):
        m = compose(placed, node_matrix(node)) if index == 0 else compose(compose(placed, node_matrix(CROWN)), node_matrix(node))
        axes = [math.sqrt(sum(m[0][i][j] ** 2 for i in range(3))) for j in range(3)]
        result[name] = (apply(m, (0, 0, 0)), max(axes), axes, extras)
    return result, placed


def create(directory, models):
    shutil.rmtree(directory, ignore_errors=True)
    source = create_fixture(directory, game_directory="base", patch=False)
    write_glb(directory / "base/models/clumps.glb")
    brushes = [((-X - 16, -Y - 16, -16), (X + 16, Y + 16, 0)), ((-X - 16, -Y - 16, TOP), (X + 16, Y + 16, TOP + 16)),
               ((-X - 16, -Y - 16, 0), (-X, Y + 16, TOP)), ((X, -Y - 16, 0), (X + 16, Y + 16, TOP)),
               ((-X, -Y - 16, 0), (X, -Y, TOP)), ((-X, Y, 0), (X, Y + 16, TOP))]
    text = '{\n"classname" "worldspawn"\n' + "".join(box(lo, hi) for lo, hi in brushes) + "}\n"
    text += '{\n"classname" "light"\n"origin" "0 0 200"\n"light" "300"\n}\n'
    text += '{\n"classname" "info_player_deathmatch"\n"origin" "0 150 32"\n}\n'
    for keys in models:
        text += '{\n"classname" "misc_model"\n"model" "models/clumps.glb"\n' + "".join(f'"{k}" "{v}"\n' for k, v in keys) + "}\n"
    source.write_text(text, encoding="utf-8")
    return source


def clump_entities(path):
    result = []
    for block in re.findall(rb"\{\n([^}]*)\}\n", Bsp(path).lump(0)):
        keys = {k.decode(): v.decode() for k, v in re.findall(rb'^"([^"\n]*)" "([^"\n]*)"$', block, re.M)}
        if keys.get("classname") == "foliage_clump":
            result.append(keys)
    return result


def numbers(text):
    return [float(v) for v in text.split()]


def check_clumps(found, wanted, label):
    """Each wanted marker matched by its place; the one with density 0 left out."""
    assert len(found) == len(wanted) - 1, (label, found)
    for name, (origin, radius, _, extras) in wanted.items():
        near = [c for c in found if math.dist(numbers(c["origin"]), origin) < 0.01]
        if name == "foliage_clump_zero":
            assert not near, (label, name, near)
            continue
        assert len(near) == 1, (label, name, origin, found)
        clump = near[0]
        assert abs(float(clump["radius"]) - radius) < 0.01, (label, name, clump, radius)
        if extras and "density" in extras:
            assert abs(float(clump["density"]) - extras["density"]) < 1e-4, (label, name, clump)
        else:
            assert "density" not in clump, (label, name, clump)
        if extras and "color" in extras:
            assert all(abs(a - b) < 1e-4 for a, b in zip(numbers(clump["color"]), extras["color"])), (label, name, clump)
            assert len(numbers(clump["color"])) == 3
        else:
            assert "color" not in clump, (label, name, clump)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    exe, root = args.compiler.resolve(), args.work_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)

    turned = [("origin", "%g %g %g" % ORIGIN), ("angles", "%g %g %g" % ANGLES), ("modelscale", "%g" % SCALE)]
    stretched_origin = (-120.0, 100.0, 40.0)
    stretched = [("origin", "%g %g %g" % stretched_origin), ("angle", "90"), ("modelscale_vec", "1 1 2")]
    directory = root / "markers"
    source = create(directory, [turned, stretched])
    common = ["-game", "grapple", "-fs_basepath", directory, "-fs_basegame", "base", "-threads", 4]
    run(exe, [*common, "-meta", source], directory, "bsp")
    bsp = source.with_suffix(".bsp")
    log = (directory / "bsp.log").read_text(encoding="utf-8")

    wanted, placed = expected(ORIGIN, ANGLES, (SCALE,) * 3)
    # The expected transform is the compiler's: every vertex of the tetrahedron lands where it says,
    # and so does the marker on the first vertex.
    verts = Bsp(bsp).lump(10)
    landed = [struct.unpack_from("<3f", verts, o) for o in range(0, len(verts), 44)]
    for vertex in TETRA:
        point = apply(placed, vertex)
        assert any(math.dist(point, p) < 0.01 for p in landed), ("vertex", vertex, point)
    assert math.dist(wanted["foliage_clump_vertex"][0], apply(placed, TETRA[0])) < 1e-6

    found = clump_entities(bsp)
    nearer_turned = [math.dist(numbers(c["origin"]), ORIGIN) < math.dist(numbers(c["origin"]), stretched_origin) for c in found]
    check_clumps([c for c, near in zip(found, nearer_turned) if near], wanted, "turned")
    wanted_stretched, _ = expected(stretched_origin, (0.0, 90.0, 0.0), (1.0, 1.0, 2.0))
    check_clumps([c for c, near in zip(found, nearer_turned) if not near], wanted_stretched, "stretched")
    assert len(found) == 6, found
    for name, (_, _, axes, _) in wanted.items():
        uneven = max(axes) > min(axes) * 1.001
        assert uneven == (name == "foliage_clump_uneven"), (name, axes)
    assert "misc_model models/clumps.glb: marker foliage_clump_uneven is scaled unevenly" in log, log[-3000:]
    assert "misc_model models/clumps.glb: marker foliage_clump_vertex is scaled unevenly" in log, log[-3000:]
    assert "misc_model models/clumps.glb: marker foliage_clump_zero: radius" in log and "left out" in log, log[-3000:]
    assert "not_a_clump" not in str(found)
    # misc_model itself is still left out of the entities.
    assert b'"misc_model"' not in Bsp(bsp).lump(0)

    # -onlyents reads the .map again and writes the same clumps.
    run(exe, ["-game", "grapple", "-fs_basepath", directory, "-fs_basegame", "base", "-onlyents", source], directory, "onlyents")
    assert clump_entities(bsp) == found, (clump_entities(bsp), found)

    # LIGHT bakes them.
    run(exe, [*common, "-vis", "-fast", source], directory, "vis")
    run(exe, [*common, "-light", "-fast", source], directory, "light", timeout=300)
    light_log = (directory / "light.log").read_text(encoding="utf-8")
    assert re.search(r"\b6 foliage clumps \(\d+ leaves\)", light_log), light_log[-3000:]
    assert sun_share.worldspawn(bsp)["_foliage_rule"] == "1"

    # A misc_model aimed at a brush entity that is not there places nothing, so writes no clumps.
    lost = root / "lost"
    source = create(lost, [turned + [("target", "nothing")]])
    run(exe, ["-game", "grapple", "-fs_basepath", lost, "-fs_basegame", "base", "-meta", source], lost, "bsp")
    assert clump_entities(source.with_suffix(".bsp")) == []
    print("model foliage clumps passed")


if __name__ == "__main__":
    main()
