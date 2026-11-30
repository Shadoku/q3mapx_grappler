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
| [Sun's share pages](#the-suns-share-page) in LIGHT | off unless `-sunshare` | on unless `-nosunshare` |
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
-samplesize 4 -lightmapsize 1024 -sunshare` in LIGHT, apart from the stamp below and the
inherited `_q3map2_cmdline` record. With `-samplesize 16` in the BSP stage and
`-nodirty -nosunshare -samplesize 16 -lightmapsize 128` in LIGHT it writes what the
profile wrote before these defaults, apart from the `_lightmap_pages` key.

## The sun's share page

The game draws real-time shadows of moving things from the sun, and darkens only
light that the baked sun gave. LIGHT therefore writes, beside each lightmap page,
how much of each luxel's stored light is the sun's.

### The pages

After each lightmap page, and after its deluxe page when deluxe maps are on, LIGHT
writes one more page of the same size: the sun's share. The pages simply follow each
other, repeating in the order light, [deluxe,] sun:

| `_lightmap_pages` | page `n` of each group of pages |
| --- | --- |
| `light` | `n`: light |
| `light deluxe` | `n`: light, `n + 1`: deluxe |
| `light sun` | `n`: light, `n + 1`: sun's share |
| `light deluxe sun` | `n`: light, `n + 1`: deluxe, `n + 2`: sun's share |

A surface's lightmap index (the first of the four in the BSP's surface record) is
the index of its light page, so it is a multiple of the number of kinds: with
deluxe maps and the share, a multiple of three. Its share is on page index + 2, or
index + 1 without deluxe maps, at the same lightmap coordinates as its light: pixel
`(x, y)` of the share page belongs to the luxel at pixel `(x, y)` of the light page.

Pages are stored as the light pages are:

- **Inside the BSP** (`-lightmapsize 128`): in the lightmap lump, 128 × 128 pixels
  a page, 3 bytes (R, G, B) a pixel, rows top down, pages one after another. Page
  `k` starts at byte `k × 49152` of the lump.
- **External** (the `grapple` default, or any other `-lightmapsize`):
  `maps/<map>/lm_NNNN.tga` beside the BSP, `NNNN` the page index in four digits
  from `0000`, the lightmap lump empty. Each is an uncompressed 24-bit TGA (image
  type 2, no colour map, no ID field), pixels stored B, G, R, rows bottom up (the
  TGA default origin, descriptor byte 0): the file's last row is the page's first.

### The value

Each share pixel is 8 bits, the same value in all three channels: 0 when none of
the luxel's light is the sun's, 255 when all of it is. It is the share of the light
*as stored*:

- `L` is the luminance of the luxel's stored light page colour, the three bytes
  written to the light page.
- `N` is the luminance of the bytes that would be stored had the sun's direct light
  been left out, everything else the same: ambient, dirt, filtering,
  supersampling, bounced light, `_minlight`, and the colour steps the stored page
  goes through: brightness, contrast, gamma, exposure, saturation, compensation,
  the scaling down of a colour brighter than `_maxlight` (255 by default) and the
  colour space.
- Luminance is `0.299 R + 0.587 G + 0.114 B` on the 0..255 bytes.
- share = clamp(1 − N / L, 0, 1), and 0 where `L` is 0. The pixel holds share × 255
  rounded to the nearest whole number.

Where the stored light is limited to `_maxlight`, light without the sun can store
as much as with it, and the share there is low or 0 although the sun shines: the
share says how much darker the stored colour would be without the sun.

"The sun" is the direct light of sun lights proper: the sky shaders' `q3map_sun`
and `q3map_sunExt` suns and `light` entities with the `_sun` key. The sky's own
light (`q3map_skyLight`), surface lights, point and spot lights, and light bounced
from anything (`-bounce`), the sun's included, count as not the sun's.

Only light style 0, the ordinary lightmap, has a share. A styled lightmap on the
same page has 0 at its pixels.

Pixels no surface uses hold 0, as the light page's do; with `-fill` the share page
goes through the same neighbour fill as the light page, so bilinear sampling at a
surface's edge mixes only shares of that surface's luxels where the light does.

A surface lightmap is still collapsed to a single pixel when it is at most 2 × 2
luxels, or when its light is even across it and so is its sun's part; its share is
then worked out from that pixel's light (the darkest of each channel) and the
smallest sun's part. Without deluxe maps identical lightmaps are still shared
between surfaces, but only when their sun's parts match as closely as their light.
Surfaces lit by vertex (`-approx`, vertex-lit shaders) have no lightmap and no share.

### `_lightmap_pages`

LIGHT writes the worldspawn key `_lightmap_pages`: the kinds of page in the order
they repeat, separated by single spaces, one of `light`, `light deluxe`,
`light sun`, `light deluxe sun`. It is written for the `grapple` game always,
replacing any earlier value, and for any other game only when the share is on
(`-sunshare` without `-nosunshare`); otherwise the entity lump is left as it was.

When the share is on but the map has no sun of light style 0 (no `q3map_sun` or
`q3map_sunExt` on a sky surface and no `_sun` light), no share pages are written
and `_lightmap_pages` does not list `sun`: a `grapple` map lit only by
`q3map_skyLight` gives `light deluxe`.

### Options

`-sunshare` turns the share on and `-nosunshare` turns it off; given both,
`-nosunshare` wins. The share is on by default for `grapple` and off for every other
game. With `-nosunshare` LIGHT writes exactly what it wrote before the share
existed, apart from the `_lightmap_pages` key (for `grapple`); with the share on,
the light and deluxe pages hold the same data as with it off, and only the page
numbering and the surfaces' lightmap indices change.

The share costs one more page per page of lightmap, and in LIGHT memory for the
sun's part of the light (12 bytes a supersampled luxel and 12 a luxel) and little time: on the game's
gallery map LIGHT `-fast` took about 3.2 seconds with it and 3.1 without, and about
15 MB more memory. `tests/sun_share.py` checks the pages, the values and the key.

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
