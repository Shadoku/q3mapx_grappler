# Grapple profile and compile stamp

## The `grapple` profile

`-game grapple` compiles maps for the Grappler game. It is the `quake3` profile
(IBSP 46, the same limits, lightmap size and lighting defaults) with three
differences:

| | `quake3` | `grapple` |
| --- | --- | --- |
| Base game folder | `baseq3` | `base`, so `-fs_basegame base` is not needed |
| `surfaceparm nograpple` | only from `scripts/custinfoparms.txt` with `-custinfoparms` | built in: surface flag `0x100000`, no content flag change |
| Deluxe maps in LIGHT | off unless `-deluxe` | on unless `-nodeluxe` |

`-custinfoparms` still works with `grapple`; a custom file that defines
`nograpple` with the same flag changes nothing. Each stage of

```sh
q3mapx -game grapple -fs_basepath <game> -meta <map>
q3mapx -game grapple -fs_basepath <game> -vis -fast <map>
q3mapx -game grapple -fs_basepath <game> -light -fast <map>
```

writes the same BSP as the `quake3` profile with `-fs_basegame base`,
`-custinfoparms` in the BSP and LIGHT stages and `-deluxe` in LIGHT, apart from
the stamp below and the inherited `_q3map2_cmdline` record.

## The compile stamp

Only the `grapple` profile writes the stamp. Other profiles leave their entity
lump as before: existing parity checks compare it against reference compilers,
and a key that changed with every option or input edit would break them.

Two keys are written to the worldspawn entity:

- `_compiled_from`: the SHA-256 of the `.map` file's bytes exactly as the BSP
  stage read them from disk, as 64 lower-case hex digits. The BSP stage (the
  default stage, with or without `-meta`) writes it, and `-onlyents` writes the
  hash of the file it re-read (a `.map`, or the `.ent` it was given). VIS and
  LIGHT leave it as it is. LIGHT reads the `.map`'s lights, but the BSP's
  geometry still comes from the file the BSP stage read.
- `_compiled_with`: the options of each stage that has run on this BSP, in the
  order they were given on the command line, the stages joined by ` | `. After
  all three stages, for example:

  ```text
  -meta | -vis -fast | -light -fast -lightmapsize 256
  ```

  The BSP stage replaces any earlier value. VIS, LIGHT and `-onlyents` append
  ` | ` and their own options to the value that is there, or start it when
  there is none. An empty option list is still a stage: a BSP stage run with no
  options followed by `-vis -fast` gives ` | -vis -fast`.

  Left out: `-game` and its value, every option beginning `-fs_` and its value,
  `-threads`, `-v`, `-connect` and their values, and the map's path. All other
  options and values are kept as given, separated by single spaces, including
  the stage's own word (`-vis`, `-light`, `-onlyents`, and `-bsp` when it is
  given). Quotes and control characters cannot be stored in the entity lump
  and are dropped from values.

Compiling the same map with the same options gives byte-identical BSPs, stamp
included. `tests/grapple_profile.py` checks the profile, the stamp after each
stage and `-onlyents`, the exclusions, and repeat compiles.
