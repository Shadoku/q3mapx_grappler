"""The grapple game profile and its compile stamp. SPDX-License-Identifier: GPL-3.0-or-later."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess

import exr
from fixtures import box, create_fixture
from integration import Bsp, run

NOGRAPPLE = 0x100000
STAMP_KEYS = (b"_compiled_from", b"_compiled_with")


def create(directory):
    """The shared fixture in a base/ folder, with one brush of a nograpple shader and the other ways
    a surface's sample size is set: a shader's, and an entity's scale and size."""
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
textures/q3mapx/coarse
{
    qer_editorimage textures/q3mapx/checker.tga
    q3map_lightmapSampleSize 8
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
    text = text.replace(marker, box((-160, 64, 0), (-96, 128, 64), "q3mapx/nograpple")
                        + box((96, -200, 0), (160, -136, 64), "q3mapx/coarse") + marker)
    text += '{\n"classname" "func_group"\n"_lightmapscale" "2"\n' + box((-160, 160, 0), (-96, 224, 64)) + "}\n"
    text += '{\n"classname" "func_group"\n"_samplesize" "8"\n' + box((0, 160, 0), (64, 224, 64)) + "}\n"
    source.write_text(text, encoding="utf-8")
    return source


def worldspawn(path):
    entities = Bsp(path).lump(0)
    first = entities[:entities.index(b"}")]
    return {k.decode(): v.decode() for k, v in re.findall(rb'^"([^"\n]*)" "([^"\n]*)"$', first, re.M)}


def shader_flags(path):
    data = Bsp(path).lump(1)
    return {data[o:o + 64].rstrip(b"\0").decode(): struct.unpack_from("<ii", data, o + 64)
            for o in range(0, len(data), 72)}


def pages(path):
    """The external lightmap pages beside a BSP, maps/<map>/lm_NNNN.exr and .tga, by name."""
    return {page.name: page.read_bytes() for page in sorted(path.with_suffix("").glob("lm_*.*"))}


def page_size(name, data):
    if name.endswith(".exr"):
        image = exr.read(data)
        return image["width"], image["height"]
    return struct.unpack_from("<HH", data, 12)


def compile_stage(exe, options, source, directory, label):
    """A stage with the old external pages removed first, so the pages left are this run's."""
    shutil.rmtree(source.with_suffix(""), ignore_errors=True)
    run(exe, [*options, source], directory, label)


def comparable(path):
    """Every lump, with the keys that record arguments, inputs and page kinds taken out of the entities."""
    bsp = Bsp(path)
    entities = re.sub(rb'^"(_q3map2_cmdline|_compiled_from|_compiled_with|_lightmap_pages)" "[^"\n]*"\n', b"",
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
    # -custinfoparms, -samplesize 4 in BSP and LIGHT, and -deluxe, -dirty, -lightmapsize 1024,
    # -sunshare and -linearlight in LIGHT, apart from the stamp and the recorded command line.
    q3_source, gr_source = create(root / "quake3"), create(root / "grapple")
    q3_base = ["-game", "quake3", "-fs_basepath", root / "quake3", "-fs_basegame", "base", "-threads", 2]
    gr_base = ["-game", "grapple", "-fs_basepath", root / "grapple", "-threads", 2]
    stages = (("bsp", ["-meta", "-custinfoparms", "-samplesize", 4], ["-meta"]),
              ("vis", ["-vis", "-fast"], ["-vis", "-fast"]),
              ("light", ["-light", "-fast", "-deluxe", "-dirty", "-samplesize", 4, "-lightmapsize", 1024,
                         "-custinfoparms", "-sunshare", "-linearlight"], ["-light", "-fast"]))
    q3_bsp, gr_bsp = q3_source.with_suffix(".bsp"), gr_source.with_suffix(".bsp")
    for label, q3_options, gr_options in stages:
        compile_stage(exe, [*q3_base, *q3_options], q3_source, root / "quake3", label)
        compile_stage(exe, [*gr_base, *gr_options], gr_source, root / "grapple", label)
        assert comparable(q3_bsp) == comparable(gr_bsp), label
        assert pages(q3_bsp) == pages(gr_bsp), label
        assert not set(worldspawn(q3_bsp)) & {k.decode() for k in STAMP_KEYS}, "stamp outside grapple"
    assert shader_flags(gr_bsp)["textures/q3mapx/nograpple"] == (NOGRAPPLE, 1)
    assert shader_flags(gr_bsp)["textures/q3mapx/stone"] == (0, 1)
    # The pages are 1024 pixels beside the map, a linear light page and its direction page; the BSP
    # holds none.
    lit = pages(gr_bsp)
    assert not Bsp(gr_bsp).lump(14)
    assert len(lit) >= 2 and len(lit) % 2 == 0, sorted(lit)
    assert [name[-4:] for name in lit] == [".exr", ".tga"] * (len(lit) // 2), sorted(lit)
    for name, page in lit.items():
        assert page_size(name, page) == (1024, 1024)
    # External pages change no shader name and need no map shader script.
    assert not list((root / "grapple/base/scripts").glob("q3map2_*.shader"))
    default_shaders = Bsp(gr_bsp).lump(1)
    stamp = worldspawn(gr_bsp)

    # -dirty given explicitly is the default; -nodirty turns the dirt off.
    gr_light = [*gr_base, "-light", "-fast"]
    compile_stage(exe, [*gr_light, "-dirty"], gr_source, root / "grapple", "light-dirty")
    assert pages(gr_bsp) == lit
    compile_stage(exe, [*gr_light, "-nodirty"], gr_source, root / "grapple", "light-nodirty")
    assert pages(gr_bsp).keys() == lit.keys() and pages(gr_bsp) != lit

    # With -samplesize 16 in BSP and -nodirty -nosunshare -nolinearlight -samplesize 16 -lightmapsize 128
    # in LIGHT the profile gives what it did before these defaults: Quake III with -custinfoparms and
    # -deluxe only.
    old_stages = (("old-bsp", ["-meta", "-custinfoparms"], ["-meta", "-samplesize", 16]),
                  ("old-vis", ["-vis", "-fast"], ["-vis", "-fast"]),
                  ("old-light", ["-light", "-fast", "-deluxe", "-custinfoparms"],
                   ["-light", "-fast", "-nodirty", "-nosunshare", "-nolinearlight", "-samplesize", 16,
                    "-lightmapsize", 128]))
    for label, q3_options, gr_options in old_stages:
        compile_stage(exe, [*q3_base, *q3_options], q3_source, root / "quake3", label)
        compile_stage(exe, [*gr_base, *gr_options], gr_source, root / "grapple", label)
        assert comparable(q3_bsp) == comparable(gr_bsp), label
    assert Bsp(gr_bsp).lump(14) and not pages(gr_bsp)
    assert Bsp(gr_bsp).lump(1) == default_shaders
    assert not list((root / "grapple/base/scripts").glob("q3map2_*.shader"))

    # Without -custinfoparms Quake III does not know the surfaceparm.
    run(exe, [*q3_base, "-meta", q3_source], root / "quake3", "bsp-plain")
    assert shader_flags(q3_source.with_suffix(".bsp"))["textures/q3mapx/nograpple"] == (0, 1)

    # The stamp after each stage, with the excluded options in several places.
    map_hash = hashlib.sha256(gr_source.read_bytes()).hexdigest()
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
    compile_stage(exe, [*gr_base, "-light", "-fast", "-nodeluxe"], gr_source, directory, "stamp-light")
    stamp = worldspawn(gr_bsp)
    assert stamp["_compiled_from"] == map_hash, stamp
    assert stamp["_compiled_with"] == "-meta -samplesize 16 -custinfoparms | -vis -saveprt | -light -fast -nodeluxe"
    # -nodeluxe leaves out the direction pages: half the pages of the default.
    assert 2 * len(pages(gr_bsp)) == len(lit)

    # -onlyents re-reads the .map and records its hash; earlier stages stay in the record.
    gr_source.write_text(gr_source.read_text(encoding="utf-8").replace("q3mapx regression", "entities only"),
                         encoding="utf-8")
    run(exe, [*gr_base, "-onlyents", gr_source], directory, "stamp-onlyents")
    stamp = worldspawn(gr_bsp)
    assert stamp["message"] == "entities only"
    assert stamp["_compiled_from"] == hashlib.sha256(gr_source.read_bytes()).hexdigest() != map_hash
    assert stamp["_compiled_with"] == ("-meta -samplesize 16 -custinfoparms | -vis -saveprt"
                                       " | -light -fast -nodeluxe | -onlyents"), stamp

    # A new BSP stage replaces the record; the same inputs give the same bytes, pages included.
    outputs = []
    for attempt in range(2):
        for label, _, options in stages:
            compile_stage(exe, [*gr_base, *options], gr_source, directory, f"repeat-{attempt}-{label}")
        # Every BSP writer puts its run's time of day in the header's marker text: leave it out.
        outputs.append((re.sub(rb"I LOVE MY Q3MAP2 [^\n]*\n", b"", gr_bsp.read_bytes()), pages(gr_bsp)))
    assert outputs[0] == outputs[1], "Repeated compiles differ"
    assert worldspawn(gr_bsp)["_compiled_with"] == "-meta | -vis -fast | -light -fast"
    print("grapple profile, nograpple flag, lighting defaults and compile stamp passed")


if __name__ == "__main__":
    main()
