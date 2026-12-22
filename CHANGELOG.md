# Changelog

User-visible changes are recorded here before each release. Versions follow
[Semantic Versioning](https://semver.org/); entries use
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) categories.
While the project is below 1.0, minor releases may change experimental interfaces.

## [Unreleased]

## [0.10.0] - 2026-12-22

### Added

- [`bspc`](docs/BSPC.md), the Quake III tool that makes bot navigation (AAS) files from
  a BSP. It builds and installs with q3mapx; `-DQ3MAPX_BUILD_BSPC=OFF` leaves it out.

### Changed

- `-leaktest` exits with code 1 when the map leaks. It used to exit with code 0,
  so a build script could not tell a leak from a finished BSP.

### Removed

- The Qt desktop workbench (`q3mapx-workbench`), its tests and its packaging.
  Builds no longer need Qt, and releases contain only the `q3mapx` compiler.
- The `Q3MAPX_BUILD_GUI` option and the `cli` preset; use `release` instead.
- The `--cli-only` option of `tools/package_windows.py`.

## [0.8.0] - 2026-12-17

### Added

- [Foliage clumps](docs/GRAPPLE-PROFILE.md#foliage-clumps): LIGHT bakes the shadow of each
  `foliage_clump` entity's leaves, made from its `origin`, `radius` and `density` by
  [the leaf rule](docs/FOLIAGE-LEAF-RULE.md) the game draws them by. Lightmaps of sample
  size up to 8 units (`-foliagesamplesize N`) are shadowed by the leaves themselves; coarser
  lightmaps and the light grid by a soft ball of the same mean shade (`-nofoliagegrid` leaves
  the grid out). Dirt ignores them. `-nofoliageshadows` leaves them all out. Worldspawn's
  `_foliage_rule` records the rule, 1, when a clump is baked. Maps without `foliage_clump`
  entities are lit exactly as before.
- [Foliage clump markers in a `misc_model`](docs/GRAPPLE-PROFILE.md#markers-in-a-misc_model):
  the BSP stage writes a `foliage_clump` entity for each empty node of a placed model whose
  name starts `foliage_clump`, at the node's place through the model's and the `misc_model`'s
  transforms, its radius the node's scale (the largest axis, with a warning, when they
  differ), its `density` and `color` from the node's glTF extras. `-onlyents` writes them
  again. Maps whose models have no markers compile exactly as before.

### Changed

- The Windows build and package use MSYS2's UCRT64 environment in place of MINGW64,
  which no longer carries assimp. The Windows runtime is now the Universal C Runtime,
  part of Windows 10 and later.

### Fixed

- Reading a BSP with an empty entity lump no longer hands a null pointer to `strnlen()`.

## [0.7.0] - 2026-12-01

### Added

- [Linear light](docs/GRAPPLE-PROFILE.md#linear-light): LIGHT can store the light it
  works out, not held at 255: light pages as half-float OpenEXR files beside the map
  (`maps/<map>/lm_NNNN.exr`, every page external), light grid points of 16 bytes with
  half-float light, and the sun's share worked out on that light. Worldspawn's
  `_light_format` is `linear`. On by default for `grapple` (`-linearlight`;
  `-nolinearlight` turns it off); gamma, sRGB, exposure, compensation, contrast and
  saturation are ignored with it. Tools that read 8-bit light refuse a linear BSP.

### Fixed

- Publishing a release waits for the draft it has just created to appear in GitHub's
  release listing, instead of failing when the listing lags by a few seconds.

## [0.6.0] - 2026-11-30

### Added

- [The sun's share page](docs/GRAPPLE-PROFILE.md#the-suns-share-page): LIGHT can
  write, after each lightmap page and its deluxe page, a page holding how much of
  each luxel's stored light is the sun's direct light (`-sunshare`, on by default
  for `grapple`; `-nosunshare` turns it off). Worldspawn's `_lightmap_pages` lists
  the kinds of page in the order they repeat.

## [0.5.0] - 2026-11-30

### Added

- [`grapple` game profile](docs/GRAPPLE-PROFILE.md): Quake III's format with the
  `base` folder, a built-in `nograpple` surfaceparm and, by default, deluxe maps,
  dirt mapping (`-nodirty` turns it off), a lightmap sample size of 4 and
  1024-pixel lightmap pages stored beside the map.
  It stamps worldspawn with the source `.map`'s SHA-256 (`_compiled_from`) and
  each stage's options (`_compiled_with`).

## [0.4.0] - 2026-10-07

First public GitHub release. Includes the compiler and native Qt workbench;
0.1.0–0.3.0 were local development packages, not GitHub releases.

### Added

- Portable Windows x64 compiler/workbench package, Ubuntu 24.04 x64 archive,
  matching project source, Windows dependency sources, runtime licences,
  revision manifests and SHA-256 checksums.
- Manual GitHub Actions release workflow with a build-only rehearsal mode,
  version/changelog validation, full Windows/Linux release regressions,
  portable package checks and draft-first publication.
- Persistent CPU workers, named pass profiles, repeatable VIS, indexed minimaps
  and optional OpenCL minimap acceleration with CPU fallback.
- Native Qt workbench with saved projects, asynchronous compile queues,
  searchable logs, game/device discovery and BSP inspection.
- Twenty-five game profiles, including native Alice, F.A.K.K.2, Allied Assault
  and early Quake III recovery; nineteen profiles support native writing.
- BSP decompilation with UV fitting, brush/entity preservation, Valve 220 MAP
  output, recovery reports, curved OBJ/ASE export and bounded patch recovery.
- Geometry, portal, cell and baked-lighting evidence; direct lighting probes,
  bounded point/spotlight fitting and workbench recovery review.
- Experimental surface lightmap density, retained patch RGBA and triangle-to-patch
  recovery, a companion NRC authoring patch, and guarded post-LIGHT geometry reduction.

### Fixed

- Validate malformed BSP/PRT/MAP input and numeric options; stage output before
  publication and preserve prior outputs on reported write/close failures.
- Reject Windows symbolic-link and reparse-point output destinations even when
  the MinGW standard library reports them as ordinary files.
- Balance BSP block trees, bound longest-path depth, preserve resolved surface
  lightmap spacing and repair VIS merge/occlusion handling.

### Known limitations

- Unsigned development binaries. Windows x64 and Ubuntu 24.04 x64 are the binary
  targets; macOS, MSVC and in-game rendering compatibility are not certified.
- GPU lighting, patch/material authoring, inferred recovery and geometry reduction
  remain experimental. Decompilation cannot reconstruct deleted editor intent.
- The Linux archive uses system libraries; install the runtime dependencies in
  `docs/RELEASE.md`. OpenCL hardware tests may skip on hosted runners.

[Unreleased]: https://github.com/themuffinator/q3mapx/compare/v0.10.0...HEAD
[0.4.0]: https://github.com/themuffinator/q3mapx/releases/tag/v0.4.0
[0.5.0]: https://github.com/themuffinator/q3mapx/compare/v0.4.0...v0.5.0
[0.6.0]: https://github.com/themuffinator/q3mapx/compare/v0.5.0...v0.6.0
[0.7.0]: https://github.com/themuffinator/q3mapx/compare/v0.6.0...v0.7.0
[0.8.0]: https://github.com/themuffinator/q3mapx/compare/v0.7.0...v0.8.0
[0.10.0]: https://github.com/themuffinator/q3mapx/compare/v0.8.0...v0.10.0
