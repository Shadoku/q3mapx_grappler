# bspc: bot navigation files

`bspc` reads a compiled Quake III BSP and writes the AAS file that bots use to
find their way around the map. It is the id Software tool, imported from
[TTimo/bspc](https://github.com/TTimo/bspc); see [provenance](UPSTREAM.md#bspc).
It builds with q3mapx and is installed next to it as `bin/bspc`
(`.exe` on Windows).

## Making an AAS file

Compile the map with q3mapx first, then run:

```sh
bspc -forcesidesvisible -bsp2aas /path/to/baseq3/maps/mymap.bsp
```

This writes `mymap.aas` beside the BSP. Run `bspc` with no arguments to list
its other switches. `-grapplereach` adds grapple hook routes.

`-forcesidesvisible` is needed for a BSP compiled with `-meta`. bspc decides
which brush sides are visible by matching them to the map's flat surfaces, and
it cannot match the merged surfaces that `-meta` writes. Without the switch it
reports `0 brush sides textured` and then `**** leaked ****` on a sealed map.

bspc writes `bspc.log` to the directory it is run from.

## Building

The `Q3MAPX_BUILD_BSPC` CMake option is on by default. Turn it off with
`-DQ3MAPX_BUILD_BSPC=OFF` to build only q3mapx. To build only bspc:

```sh
cmake --build --preset release --target bspc
```

bspc needs a C compiler and a thread library, and none of q3mapx's other
dependencies. Its target is defined in `tools/quake3/bspc/CMakeLists.txt`,
with the same source list and `-ffast-math` setting as the upstream Makefile.

The `bspc` test compiles a small map with q3mapx, runs bspc on it and checks
that the AAS file has areas bots can walk between.

## Changes to the imported source

- `deps/botlib/l_script.c` declares `COM_Compress` before calling it.
- `l_threads.c` and `deps/botlib/l_precomp.c` use the types that the Windows
  `CreateThread` and `ctime` functions expect.

GCC 14 and later refuse the original code in all three places. Each change is
marked with a `q3mapx:` comment.

The Windows build compiles and links with MinGW-w64, and it has not yet been
run on Windows.
