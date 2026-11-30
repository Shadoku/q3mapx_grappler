# Grapple profile and compile stamp

## The `grapple` profile

`-game grapple` compiles maps for the Grappler game. It is the `quake3` profile
(IBSP 46, the same limits, in-BSP lightmap size and lighting defaults) with these
differences:

| | `quake3` | `grapple` |
| --- | --- | --- |
| Base game folder | `baseq3` | `base`, so `-fs_basegame base` is not needed |
| `surfaceparm nograpple` | only from `scripts/custinfoparms.txt` with `-custinfoparms` | built in: surface flag `0x100000`, no content flag change |
| Deluxe maps in LIGHT | off unless `-deluxe` | on unless `-nodeluxe` |
| Dirt mapping in LIGHT | off unless `-dirty` | on unless `-nodirty` |
| Default sample size in BSP and LIGHT | 16 units | 4 units, as `-samplesize 4` |
| Lightmap pages in LIGHT | 128 pixels, in the BSP | 1024 pixels, as `-lightmapsize 1024`: `maps/<map>/lm_NNNN.tga` beside the BSP, its lightmap lump empty |

`-custinfoparms` still works with `grapple`; a custom file that defines
`nograpple` with the same flag changes nothing. `-dirty` is accepted and does
what the default does.

The sample size default is the one a surface falls back to, so it acts exactly
as `-samplesize 4` given to both stages: a shader's `q3map_lightmapSampleSize`
or an entity's `_samplesize` still takes its place, an entity's
`_lightmapscale` scales it, and `-minsamplesize` still limits it. `-samplesize N`
replaces it; give the same value to both stages.

The page size default is taken only when neither `-lightmapsize` nor
`-extlmhacksize` is given, and then it works as `-lightmapsize 1024`. The pages
are the game's own external lightmaps: no shader is renamed and no
`scripts/q3map2_<map>.shader` is written. `-lightmapsize 128` gives the old
128-pixel pages inside the BSP; another size gives external pages of that size.

Each stage of

```sh
q3mapx -game grapple -fs_basepath <game> -meta <map>
q3mapx -game grapple -fs_basepath <game> -vis -fast <map>
q3mapx -game grapple -fs_basepath <game> -light -fast <map>
```

writes the same BSP and pages as the `quake3` profile with `-fs_basegame base`,
`-custinfoparms -samplesize 4` in the BSP stage and `-custinfoparms -deluxe -dirty
-samplesize 4 -lightmapsize 1024` in LIGHT, apart from the stamp below and the
inherited `_q3map2_cmdline` record. With `-samplesize 16` in the BSP stage and
`-nodirty -samplesize 16 -lightmapsize 128` in LIGHT it writes what the profile
wrote before these three defaults.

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
and external pages included, apart from the inherited `I LOVE MY Q3MAP2 ... on
<date>` marker text every BSP writer puts in the header, which holds the time
of the run. `tests/grapple_profile.py` checks the profile and its defaults, the
stamp after each stage and `-onlyents`, the exclusions, and repeat compiles.
