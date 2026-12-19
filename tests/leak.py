"""A map with a hole in its hull: the leak file, and -leaktest stopping the build.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import argparse
from pathlib import Path
import shutil
import subprocess

from fixtures import box, create_fixture
from integration import Bsp

WALL = box((256, -272, 0), (272, 272, 256))


def compile_map(exe, directory, options, leak):
    """Compile the shared fixture, optionally without one outer wall; return its path and the log."""
    shutil.rmtree(directory, ignore_errors=True)
    source = create_fixture(directory)
    if leak:
        text = source.read_text(encoding="utf-8")
        assert text.count(WALL) == 1
        source.write_text(text.replace(WALL, ""), encoding="utf-8")
    result = subprocess.run([str(exe), "-game", "quake3", "-fs_basepath", str(directory), "-threads", "2",
                             "-meta", *options, str(source)], cwd=directory,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    output = result.stdout.decode("utf-8", errors="replace")
    (directory / "bsp.log").write_text(output, encoding="utf-8")
    # A crash must not pass for a reported leak.
    assert result.returncode in (0, 1), f"exit {result.returncode}\n{output[-4000:]}"
    return source, output


def leak_line(source):
    """The points of the .lin file, which an editor draws from an entity to the outside."""
    points = [tuple(map(float, line.split())) for line in source.with_suffix(".lin").read_text().splitlines()]
    assert len(points) >= 2 and all(len(point) == 3 for point in points), points
    return points


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    exe, root = args.compiler.resolve(), args.work_dir.resolve()

    source, output = compile_map(exe, root / "sealed", ["-leaktest"], leak=False)
    assert "leaked" not in output, output[-4000:]
    assert not source.with_suffix(".lin").exists(), "A sealed map wrote a leak file"
    Bsp(source.with_suffix(".bsp"))

    source, output = compile_map(exe, root / "leaktest", ["-leaktest"], leak=True)
    assert "MAP LEAKED, ABORTING LEAKTEST" in output, output[-4000:]
    assert not source.with_suffix(".bsp").exists(), "-leaktest wrote a BSP for a leaked map"
    points = leak_line(source)
    # The line starts outside the hull, past the missing wall, and ends at an entity inside it.
    assert points[0][0] > 256 and abs(points[-1][0]) < 256, points

    # Without -leaktest the leak is still reported, and the map is still compiled.
    source, output = compile_map(exe, root / "leaked", [], leak=True)
    assert "leaked" in output and "ABORTING" not in output, output[-4000:]
    assert leak_line(source) == points
    Bsp(source.with_suffix(".bsp"))
    print("leak: sealed, -leaktest and leaked builds behave as expected")


if __name__ == "__main__":
    main()
