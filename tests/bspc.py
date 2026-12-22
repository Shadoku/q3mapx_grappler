"""bspc makes a bot navigation (AAS) file from a BSP that q3mapx compiled.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import argparse
from pathlib import Path
import re
import shutil
import struct
import subprocess

from fixtures import create_fixture


def run(command, directory, log):
    result = subprocess.run([str(part) for part in command], cwd=directory,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    # bspc ends lines with \r\n itself, which Windows turns into \r\r\n; it also draws progress with \r.
    output = re.sub(r"[\r\n]+", "\n", result.stdout.decode("utf-8", errors="replace"))
    (directory / log).write_text(output, encoding="utf-8")
    assert result.returncode == 0, f"exit {result.returncode}\n{output[-4000:]}"
    return output


def count(output, label):
    """A number that -aasinfo prints, such as "numareas = 33" or "    67 walk"."""
    match = re.search(rf"^{label} = (\d+)$|^\s*(\d+) {label}$", output, re.MULTILINE)
    assert match, f"no {label} in\n{output[-4000:]}"
    return int(match.group(1) or match.group(2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--bspc", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    args = parser.parse_args()
    root = args.work_dir.resolve()
    shutil.rmtree(root, ignore_errors=True)
    source = create_fixture(root)
    run([args.compiler.resolve(), "-game", "quake3", "-fs_basepath", root, "-threads", "2", "-meta", source],
        root, "bsp.log")

    # A -meta BSP needs -forcesidesvisible: bspc cannot match its merged surfaces to brush sides.
    bspc = args.bspc.resolve()
    run([bspc, "-forcesidesvisible", "-bsp2aas", source.with_suffix(".bsp")], root, "aas.log")
    aas = source.with_suffix(".aas")
    ident, version = struct.unpack("<4si", aas.read_bytes()[:8])
    assert (ident, version) == (b"EAAS", 5), (ident, version)

    # The room has a floor, a pillar to step off and a door, so bots can walk through it.
    info = run([bspc, "-aasinfo", aas], root, "aasinfo.log")
    assert count(info, "numareas") > 1, info[-4000:]
    assert count(info, "walk") > 0, info[-4000:]


if __name__ == "__main__":
    main()
