"""The grapple game profile and its compile stamp. SPDX-License-Identifier: GPL-3.0-or-later."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess

from fixtures import box, create_fixture
from integration import Bsp, run

NOGRAPPLE = 0x100000
STAMP_KEYS = (b"_compiled_from", b"_compiled_with")


def create(directory):
    """The shared fixture in a base/ folder, with one brush of a nograpple shader."""
    shutil.rmtree(directory, ignore_errors=True)
    source = create_fixture(directory, game_directory="base")
    scripts = directory / "base/scripts"
    shader = scripts / "q3mapx_tests.shader"
    shader.write_text(shader.read_text(encoding="utf-8") + """
textures/q3mapx/nograpple
{
    qer_editorimage textures/q3mapx/checker.tga
    surfaceparm nograpple
    {
        map textures/q3mapx/checker.tga
    }
}
""", encoding="utf-8")
    # The format q3map2 reads with -custinfoparms: content flags, then surface flags.
    (scripts / "custinfoparms.txt").write_text("{\n}\n{\n\tnograpple 0x100000\n}\n", encoding="utf-8")
    marker = '}\n{\n"classname" "info_player_deathmatch"'
    text = source.read_text(encoding="utf-8")
    assert marker in text
    source.write_text(text.replace(marker, box((-160, 64, 0), (-96, 128, 64), "q3mapx/nograpple") + marker),
                      encoding="utf-8")
    return source


def worldspawn(path):
    entities = Bsp(path).lump(0)
    first = entities[:entities.index(b"}")]
    return {k.decode(): v.decode() for k, v in re.findall(rb'^"([^"\n]*)" "([^"\n]*)"$', first, re.M)}


def shader_flags(path):
    data = Bsp(path).lump(1)
    return {data[o:o + 64].rstrip(b"\0").decode(): struct.unpack_from("<ii", data, o + 64)
            for o in range(0, len(data), 72)}


def comparable(path):
    """Every lump, with the keys that record arguments and inputs taken out of the entities."""
    bsp = Bsp(path)
    entities = re.sub(rb'^"(_q3map2_cmdline|_compiled_from|_compiled_with)" "[^"\n]*"\n', b"",
                      bsp.lump(0), flags=re.M)
    return [entities, *(bsp.lump(n) for n in range(1, 17))]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    exe, root = args.compiler.resolve(), args.work_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)

    catalog = json.loads(subprocess.run([str(exe), "-games"], cwd=root, capture_output=True,
                                        check=True, timeout=15).stdout)
    profiles = {p["id"]: p for p in catalog["profiles"]}
    grapple, quake3 = profiles["grapple"], profiles["quake3"]
    assert grapple["base_directory"] == "base" and grapple["native_write"], grapple
    for key in ("shader_directory", "bsp_ident", "bsp_version", "lightmap_size"):
        assert grapple[key] == quake3[key], key

    # Each stage of the grapple profile gives Quake III's BSP with -fs_basegame base,
    # -custinfoparms and -deluxe, apart from the stamp and the recorded command line.
    q3_source, gr_source = create(root / "quake3"), create(root / "grapple")
    q3_base = ["-game", "quake3", "-fs_basepath", root / "quake3", "-fs_basegame", "base", "-threads", 2]
    gr_base = ["-game", "grapple", "-fs_basepath", root / "grapple", "-threads", 2]
    stages = (("bsp", ["-meta", "-custinfoparms"], ["-meta"]),
              ("vis", ["-vis", "-fast"], ["-vis", "-fast"]),
              ("light", ["-light", "-fast", "-deluxe", "-custinfoparms"], ["-light", "-fast"]))
    for label, q3_options, gr_options in stages:
        run(exe, [*q3_base, *q3_options, q3_source], root / "quake3", label)
        run(exe, [*gr_base, *gr_options, gr_source], root / "grapple", label)
        q3_bsp, gr_bsp = q3_source.with_suffix(".bsp"), gr_source.with_suffix(".bsp")
        assert comparable(q3_bsp) == comparable(gr_bsp), label
        assert not set(worldspawn(q3_bsp)) & {k.decode() for k in STAMP_KEYS}, "stamp outside grapple"
    gr_bsp = gr_source.with_suffix(".bsp")
    assert shader_flags(gr_bsp)["textures/q3mapx/nograpple"] == (NOGRAPPLE, 1)
    assert shader_flags(gr_bsp)["textures/q3mapx/stone"] == (0, 1)
    lit = Bsp(gr_bsp).lump(14)
    assert lit

    # Without -custinfoparms Quake III does not know the surfaceparm.
    run(exe, [*q3_base, "-meta", q3_source], root / "quake3", "bsp-plain")
    assert shader_flags(q3_source.with_suffix(".bsp"))["textures/q3mapx/nograpple"] == (0, 1)

    # The stamp after each stage, with the excluded options in several places.
    map_hash = hashlib.sha256(gr_source.read_bytes()).hexdigest()
    stamp = worldspawn(gr_bsp)
    assert stamp["_compiled_from"] == map_hash, stamp
    assert stamp["_compiled_with"] == "-meta | -vis -fast | -light -fast", stamp
    directory = root / "grapple"
    home = directory / "home"
    # Nothing listens on the -connect address; the compiler carries on without feedback.
    run(exe, ["-v", "-connect", "127.0.0.1:39999", "-game", "GRAPPLE", "-threads", 2, "-fs_basepath", directory, "-meta",
              "-fs_homepath", home, "-samplesize", 16, "-custinfoparms", gr_source], directory, "stamp-bsp")
    assert worldspawn(gr_bsp)["_compiled_with"] == "-meta -samplesize 16 -custinfoparms"
    assert worldspawn(gr_bsp)["_compiled_from"] == map_hash
    run(exe, ["-threads", 1, "-game", "grapple", "-vis", "-fs_basepath", directory, "-saveprt", "-v",
              gr_source], directory, "stamp-vis")
    assert worldspawn(gr_bsp)["_compiled_with"] == "-meta -samplesize 16 -custinfoparms | -vis -saveprt"
    # LIGHT reads the .map's lights, but the stamp keeps the hash of the map the BSP was built from.
    gr_source.write_text(gr_source.read_text(encoding="utf-8") + "// edited after BSP\n", encoding="utf-8")
    run(exe, [*gr_base, "-light", "-fast", "-nodeluxe", gr_source], directory, "stamp-light")
    stamp = worldspawn(gr_bsp)
    assert stamp["_compiled_from"] == map_hash, stamp
    assert stamp["_compiled_with"] == "-meta -samplesize 16 -custinfoparms | -vis -saveprt | -light -fast -nodeluxe"
    # -nodeluxe leaves out the direction pages: half the lightmap data of the default.
    assert 2 * len(Bsp(gr_bsp).lump(14)) == len(lit)

    # -onlyents re-reads the .map and records its hash; earlier stages stay in the record.
    gr_source.write_text(gr_source.read_text(encoding="utf-8").replace("q3mapx regression", "entities only"),
                         encoding="utf-8")
    run(exe, [*gr_base, "-onlyents", gr_source], directory, "stamp-onlyents")
    stamp = worldspawn(gr_bsp)
    assert stamp["message"] == "entities only"
    assert stamp["_compiled_from"] == hashlib.sha256(gr_source.read_bytes()).hexdigest() != map_hash
    assert stamp["_compiled_with"] == ("-meta -samplesize 16 -custinfoparms | -vis -saveprt"
                                       " | -light -fast -nodeluxe | -onlyents"), stamp

    # A new BSP stage replaces the record; the same inputs give the same bytes.
    outputs = []
    for attempt in range(2):
        for label, _, options in stages:
            run(exe, [*gr_base, *options, gr_source], directory, f"repeat-{attempt}-{label}")
        outputs.append(gr_bsp.read_bytes())
    assert outputs[0] == outputs[1], "Repeated compiles differ"
    assert worldspawn(gr_bsp)["_compiled_with"] == "-meta | -vis -fast | -light -fast"
    print("grapple profile, nograpple flag, deluxe default and compile stamp passed")


if __name__ == "__main__":
    main()
