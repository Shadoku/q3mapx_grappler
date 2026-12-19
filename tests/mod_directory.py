"""-fs_game: shaders of a mod folder are loaded, ahead of the base game's.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import argparse
from pathlib import Path
import shutil
import struct

from fixtures import box, create_fixture
from integration import Bsp, run

NOMARKS, NODLIGHT = 0x20, 0x20000


def surface_flags(path):
    lump = Bsp(path).lump(1)
    return {lump[i:i + 64].split(b"\0")[0].decode(): struct.unpack_from("<i", lump, i + 64)[0]
            for i in range(0, len(lump), 72)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    exe, root = args.compiler.resolve(), args.work_dir.resolve()
    shutil.rmtree(root, ignore_errors=True)
    source = create_fixture(root)
    # The mod has a shader of its own, and its own version of one of the base game's.
    scripts = root / "mymod/scripts"
    scripts.mkdir(parents=True)
    (scripts / "shaderlist.txt").write_text("mod\n", encoding="utf-8")
    (scripts / "mod.shader").write_text("""
textures/q3mapx/modonly
{
    surfaceparm nomarks
    { map textures/q3mapx/checker.tga }
}
textures/q3mapx/stone
{
    surfaceparm nodlight
    { map textures/q3mapx/checker.tga }
}
""", encoding="utf-8")
    marker = '}\n{\n"classname" "info_player_deathmatch"'
    text = source.read_text(encoding="utf-8")
    assert text.count(marker) == 1
    source.write_text(text.replace(marker, box((-160, 64, 0), (-96, 128, 64), "q3mapx/modonly") + marker),
                      encoding="utf-8")
    base = ["-game", "quake3", "-fs_basepath", root, "-threads", "2"]
    output = source.with_suffix(".bsp")

    run(exe, [*base, "-meta", source], root, "base-only")
    flags = surface_flags(output)
    assert flags == {"textures/q3mapx/modonly": 0, "textures/q3mapx/stone": 0}, flags
    output.unlink()

    run(exe, [*base, "-fs_game", "mymod", "-meta", source], root, "with-mod")
    flags = surface_flags(output)
    assert flags == {"textures/q3mapx/modonly": NOMARKS, "textures/q3mapx/stone": NODLIGHT}, flags
    print("mod directory: mod shaders load and replace the base game's")


if __name__ == "__main__":
    main()
