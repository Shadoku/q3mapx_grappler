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
| [Linear light](#linear-light) in LIGHT | off unless `-linearlight` | on unless `-nolinearlight` |
| Default sample size in BSP and LIGHT | 16 units | 4 units, as `-samplesize 4` |
| Lightmap pages in LIGHT | 128 pixels, in the BSP | 1024 pixels, as `-lightmapsize 1024`: `maps/<map>/lm_NNNN.exr` and `.tga` beside the BSP, its lightmap lump empty |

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
`scripts/q3map2_<map>.shader` is written. With `-nolinearlight`, `-lightmapsize 128`
gives the old 128-pixel pages inside the BSP; another size gives external pages of
that size. With linear light every page is beside the BSP, whatever its size.

Each stage of

```sh
q3mapx -game grapple -fs_basepath <game> -meta <map>
q3mapx -game grapple -fs_basepath <game> -vis -fast <map>
q3mapx -game grapple -fs_basepath <game> -light -fast <map>
```

writes the same BSP and pages as the `quake3` profile with `-fs_basegame base`,
`-custinfoparms -samplesize 4` in the BSP stage and `-custinfoparms -deluxe -dirty
-samplesize 4 -lightmapsize 1024 -sunshare -linearlight` in LIGHT, apart from the stamp
below and the inherited `_q3map2_cmdline` record. With `-samplesize 16` in the BSP stage
and `-nodirty -nosunshare -nolinearlight -samplesize 16 -lightmapsize 128` in LIGHT it
writes what the profile wrote before these defaults, apart from the `_lightmap_pages` key.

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

Pages are stored as the light pages are (with [linear light](#linear-light) the light
pages are OpenEXR files and every page is external; the share and deluxe pages stay
24-bit TGA files):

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
the luxel's light is the sun's, 255 when all of it is. With
[linear light](#the-suns-share-on-linear-light) it is the share of the linear light.
Without it, it is the share of the light *as stored*:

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

## Linear light

The game lights with the light the compiler worked out, not with 8-bit bytes held at
255. With linear light LIGHT stores each light page as half-float OpenEXR beside the
map, and each light grid point as half floats in the BSP, in the same unit and never
held at a limit.

### Options and the key

`-linearlight` turns it on and `-nolinearlight` turns it off; given both,
`-nolinearlight` wins. It is on by default for `grapple` and off for every other
game. It needs a game whose BSP is IBSP (Quake III's layout); LIGHT stops with an
error otherwise. With it off, LIGHT writes exactly what it wrote before linear light
existed, for every game.

With it on, LIGHT writes the worldspawn key `_light_format` with the value `linear`.
With it off, LIGHT takes away any `_light_format` key an earlier compile left. A BSP
whose worldspawn has `"_light_format" "linear"` is a linear BSP: everything below
holds for it, and only for it. A reader tells the two kinds apart by this key alone.

### The unit

A stored value of 1.0 is the light the 8-bit page stores as 255. Each channel is
the compiler's colour for the luxel at the point where the 8-bit path turns it into
bytes (after dirt, filtering, supersampling, bounced light, ambient and
`_minlight`), times the brightness scales, divided by 255:

```text
value = max(0, colour × brightness) / 255
```

`brightness` is `-brightness` (default 1) or the surface shader's
`q3map_lightmapBrightness`; for the grid it is `-gridscale`, times
`-gridambientscale` for the ambient part. A scale of 0 or less counts as 1, as in
the 8-bit path. The value is linear (no gamma, no sRGB), never held at 1.0 or at
`_maxlight`, and never negative.

Where the 8-bit path stores a colour under 255 in every channel, `round(value × 255)`
is within 1 of the byte (the bytes are truncated, the halves rounded). Where it held
a brighter colour, it scaled the colour down so that its brightest channel is 255;
float rounding in that scaling sometimes stores 254 there.

### Light pages

Every page is a file beside the BSP, whatever the page size (`-lightmapsize 128`
included), and the BSP's lightmap lump (lump 14) is empty. The pages are numbered
in turn exactly as without linear light (`_lightmap_pages` and the surfaces'
lightmap indices are unchanged; see [the sun's share page](#the-pages)): page `n` is
`maps/<map>/lm_NNNN.exr` when it is a light page and `maps/<map>/lm_NNNN.tga` when it
is a deluxe or a sun's share page, `NNNN` the index in four digits from `0000`. A
surface's lightmap index is the index of its `.exr` light page. Deluxe and share
pages are the 24-bit TGA files [described above](#the-pages), unchanged. When LIGHT
writes page `n` it removes a file of page `n` with the other extension, and after
the last page it removes `lm_NNNN.exr` and `.tga` files of higher indices.

Each light page is an OpenEXR 2.0 file, single part, scan lines, written by the
compiler itself (`tools/quake3/q3map2/exr_write.cpp`). All numbers are little-endian.

1. Bytes 0–3: the magic number `76 2f 31 01`. Bytes 4–7: the version field, 2
   (version 2 with no flags: single part, scan lines, short names).
2. The header: these attributes in this order, each as its name, a 0 byte, its type
   name, a 0 byte, its size in bytes as a 32-bit integer, and its value:

   | Name | Type | Size | Value |
   | --- | --- | --- | --- |
   | `channels` | `chlist` | 55 | `B`, `G`, `R` in this order, each as its name, a 0 byte, its pixel type 1 (HALF) as a 32-bit integer, pLinear 0 and three reserved 0 bytes, x sampling 1 and y sampling 1 (32-bit each); then a 0 byte |
   | `compression` | `compression` | 1 | 3 (ZIP) |
   | `dataWindow` | `box2i` | 16 | xMin 0, yMin 0, xMax width − 1, yMax height − 1 (32-bit each) |
   | `displayWindow` | `box2i` | 16 | the same |
   | `lineOrder` | `lineOrder` | 1 | 0 (INCREASING_Y) |
   | `pixelAspectRatio` | `float` | 4 | 1.0 |
   | `screenWindowCenter` | `v2f` | 8 | 0.0, 0.0 |
   | `screenWindowWidth` | `float` | 4 | 1.0 |

   then a 0 byte that ends the header.
3. The offset table: the 64-bit file offset of each block of 16 scan lines,
   `ceil(height / 16)` of them, in order.
4. The blocks, in order of y: the block's first scan line y (32-bit), the size of its
   data in bytes (32-bit), and the data. Uncompressed, a block's data is each of its
   scan lines in turn (16, or fewer in the last block), each line the width's `B`
   halves, then its `G` halves, then its `R` halves, pixel x = 0 first. ZIP data is
   that data with its bytes reordered (the bytes at even positions, then the bytes at
   odd positions), then each byte after the first replaced by
   `(byte − previous byte + 128) mod 256` (the previous byte of the reordered data,
   before its own replacement), then compressed as one zlib stream (RFC 1950). A
   block whose compressed data would not be smaller than its uncompressed data is
   stored uncompressed; its size then equals the uncompressed size, which is how a
   reader tells.

A half is an IEEE 754 binary16. The writer rounds to the nearest half (ties to even),
holds values above the largest half (65504) at it, and writes 0 for anything that is
not greater than 0. No value is infinite or NaN.

Scan line y = 0, the file's first, is the page's first row: the row at lightmap
coordinate t = 0, the same row the TGA files store last (they are stored bottom up),
so a viewer shows both the same way up. Pixel `(x, y)` of the light page belongs to
the luxel at pixel `(x, y)` of the deluxe and share pages after it.

Pixels no surface uses hold 0. With `-fill` the light page goes through the same
neighbour fill as the 8-bit page, on the linear values, so bilinear sampling at a
surface's edge mixes only that surface's luxels (with `-fillpink`: 1, 0, 1).

### The light grid

The grid stays in the light grid lump (lump 15) with the same dimensions and order
of points as the 8-bit grid (x fastest, then y, then z; worldspawn's `gridsize`,
default `64 64 128`, and the world's bounds give them). Each point is 16 bytes in
place of 8:

| Bytes | Value |
| --- | --- |
| 0–5 | ambient R, G, B: three halves |
| 6–11 | directed R, G, B: three halves |
| 12–13 | the direction, exactly as the 8-bit grid's bytes 6–7 |
| 14–15 | 0 |

The light is in the unit above; the grid's own steps (`-gridscale`,
`-gridambientscale`, `-griddirectionality`, `-gridambientdirectionality`,
`_mingridlight`) apply before it as they do before the bytes. The 8-bit grid's
forcing of a point's ambient to 1 when its ambient bytes are 0 and its directed
bytes are not does not apply to the halves. The direction is the one the directed
light comes from: byte 12 is `int(acos(z) in degrees × 255 / 360)` and byte 13 is
`int(atan2(y, x) in degrees × 255 / 360) & 255`, with `(0, 0)` for straight up and
`(128, 0)` for straight down. Only light style 0 is stored, as in the 8-bit lump.

### The sun's share on linear light

With linear light the share page holds, for each luxel,
share = clamp(1 − lum(N) / lum(L), 0, 1), and 0 where lum(L) is 0, times 255
rounded to the nearest whole number:

- `L` is the luxel's stored linear light, the light page's value.
- `N` is the same value with the sun's direct light left out (the sun as defined
  [above](#the-value): `q3map_sun`, `q3map_sunExt` and `_sun` lights), everything
  else the same, in the same unit and also never held.
- lum(c) = 0.299 R + 0.587 G + 0.114 B.

Because nothing is held, a luxel lit brightly by another light still shows the sun's
part. The rest of [the share page](#the-suns-share-page) is unchanged.

### Options that are ignored

The 8-bit path's colour steps other than the brightness scales do not apply. When
linear light is on, LIGHT logs `Linear light: ... is ignored` for each that is set
to anything but its neutral value (by an option or by the game's defaults) and
compiles as if it were neutral, in every output, vertex colours included:

| Option | Neutral |
| --- | --- |
| `-gamma` | 1 |
| `-sRGBlight`, and the lightmap part of `-sRGB` | off (and so the falloff tolerance adjustment it makes) |
| `-exposure` | 0 |
| `-compensate` | 1 |
| `-contrast` | 0 (a factor of 1) |
| `-saturation` | 1 |

`_maxlight` limits only the 8-bit outputs (vertex colours). `-sRGBtex` and
`-sRGBcolor` are about input colours and still apply.

### Other outputs

Vertex colours (in the draw vertices of every surface, and the only light of
surfaces with no lightmap) stay 8 bits through the 8-bit path, as do deluxe pages
and share pages. All other lumps are as without linear light, apart from
worldspawn's `_light_format` and the grid lump. The page layout (which surface's
luxels land at which pixels of which page) is the same as with `-nolinearlight` and
the same options.

### Later stages and tools on a linear BSP

The BSP reader recognises a linear BSP by its key and reads its grid as 16-byte
points; the writer writes 16-byte points for a BSP whose entity data has the key.

- `-bounce N`: each pass writes linear pages and grid.
- VIS, `-onlyents`, `-scale`, `-shift`: keep the linear grid. `-onlyents` keeps
  `_light_format` from the BSP, as it keeps `gridsize`; it does not keep
  `_lightmap_pages`, which it did not keep before either.
- LIGHT again: rebuilds everything; with `-nolinearlight` the key goes and the grid
  is 8-bit again. With `-nogrid` and linear light on a BSP whose grid is 8-bit, the
  old bytes are stored over 255, with a warning.
- `-info`: counts the grid's points and gives its size as 16 bytes a point.
- `-inspect`: reads the entity lump of an IBSP file and reports the light grid's
  records as 16 bytes for a linear BSP, with a note.
- `-analyze`: unchanged; it guesses lump kinds from their sizes and names no grid.
- Refused with an error that says the BSP holds linear light, before anything is
  written: `-export` and `-import` (8-bit lightmaps in the BSP), `-json` unpacking,
  `-convert` to a BSP format or to ASE or OBJ (`-convert` to `map`, `map_bp` and
  `map_220`, and `-decompile`, work), `-mergebsp`, and the lighting evidence of
  `-bsp-evidence -lighting` and of LIGHT's `-probes` and light fitting.

### Cost

On the game's gallery map (`-meta`, `-vis -fast`, `-light -fast`) LIGHT took about
3.9 seconds with linear light and 3.8 without, and about 10–15 MB more memory. Its
1024-pixel light page is 0.9 MB as OpenEXR against 3 MB as TGA; 0.77% of its used
luxels are over 1.0, and the brightest is 15.6. `tests/linear_light.py` checks the
key, the pages, the grid, the share and the later stages; `tests/exr_write.py`
checks the OpenEXR writer.

## Foliage clumps

The game draws a tree's crown as clumps of leaves, each from a `foliage_clump` entity's
record alone by [the leaf rule](FOLIAGE-LEAF-RULE.md). LIGHT makes the same leaves from the
same record and bakes their shadow. It does this for every game; a map with no
`foliage_clump` entity is lit exactly as before, byte for byte.

### The entity

A `foliage_clump` is a point entity:

| Key | Value |
| --- | --- |
| `origin` | the clump's middle, map units |
| `radius` | map units, default 64 |
| `density` | default 1 |
| `color` | the game's; LIGHT does not read it |

The keys are read in double precision, as the rule asks. A clump whose radius or density is
not above 0 is left out, with a warning naming its origin. The BSP stage keeps the entity
in the entity lump as any point entity; LIGHT reads it from there.

### Markers in a `misc_model`

A model can carry its own clumps, so that a tree is one `misc_model`: a node of the model's
file with no mesh whose name starts `foliage_clump` (`foliage_clump_top`, ...) is a marker.
The BSP stage writes a `foliage_clump` entity for each marker of each `misc_model` it places
(on the world, or on the brush entity it targets), after the map's own entities, and the
game and LIGHT take it as any other. The game reads a `misc_model`'s clumps from these
entities alone, never from its file.

| Key written | From |
| --- | --- |
| `origin` | the marker's place, through the nodes above it in the file and then exactly the transform the model's vertices take (the turn from Y up to Z up, `modelscale` or `modelscale_vec`, `angles` or `angle`, `origin`), from the world's origin even on a brush entity |
| `radius` | the length of the marker's axes after the same transforms: a marker of scale 1 is a clump of radius 1 map unit, times its parents' and the `misc_model`'s scale. When the three differ, the largest, with a warning naming the model and the marker |
| `density` | the node's glTF `extras` `density`, a number; left out when it has none, so the default 1 applies |
| `color` | the node's glTF `extras` `color`, three numbers 0 to 1, written `r g b`; left out when it has none |

Numbers are written with at most four decimals. A marker whose radius or density is not above
0 is left out, with a warning naming the model and the marker. A marker is never drawn,
solid or a shadow of its own; the model's meshes are placed as before. A map whose models
have no markers compiles byte for byte as before. `-onlyents` reads the `.map` and the models
again and writes the same entities. The markers are read from the file's node tree as
assimp gives it before the loader flattens it, so a format that keeps named empty nodes
(glTF, GLB) can carry them; assimp 5.3 keeps a glTF node's `extras` as its metadata.
`tests/model_foliage_clumps.py` holds a GLB with markers under a moved, turned and scaled
parent, placed by a turned and scaled `misc_model`, to its vertices' places.

### What LIGHT does

Each clump has `max(1, round(density × 160 × (radius / 64)³))` leaves, each a flat diamond
of two triangles, placed, turned and sized by the rule (rule 1). The leaves are not
surfaces: nothing is added to the BSP, they give off and bounce no light, and they take
none. They only stand in the way of light, in one of two ways:

- **Leaves**, on a fine lightmap: a lightmap whose sample size (the size it is lit at, after
  a shader's or entity's sample size and any increase to fit the page) is at most
  `-foliagesamplesize` units, 8 by default, is traced against every leaf as an opaque
  triangle that blocks a ray from either side. At the `grapple` default of 4 units the
  ground shows dappled shadow: deep where leaves overlap, lit through the gaps.
- **A soft ball**, everywhere else: a coarser lightmap, the vertex light of a surface with
  no lightmap, and the light grid skip the leaves and take each clump as a ball of its
  radius about its middle. A ray's light is multiplied by `exp(−k × c)` for each ball it
  crosses, where `c` is the length of its way through the ball (up to where the ray first
  enters a solid leaf of the map, so that a sun's ray, which is traced on through the sky,
  is not dimmed by a ball beyond it) and

  ```text
  k = (the sum of the clump's leaves' areas / 2) / (4/3 × pi × radius³)
  ```

  The leaves fill the ball evenly and face every way, so a leaf of area `A` shows `A / 2` to
  a ray on average; `k` is the share of a ray's light they would take per unit of its way.
  It is about `0.0067 × density` a unit (a leaf at size 1 is 89.6 square units), whatever
  the radius. Nothing is fitted: in `tests/foliage_clumps.py`, under a sun straight
  overhead, the mean light over a clump's shadow is within a tenth of the leaves' (for a
  clump of radius 48 and density 1.5, 0.791 of the open floor's light under leaves, 0.786
  under the ball at 16 units a luxel and 0.775 at 4; radius 32, density 3: 0.747, 0.812
  and 0.769).

  The light grid is darkened by the balls, so a grid point inside a crown, or under it, is
  darker than one above it. `-nofoliagegrid` leaves the grid as without clumps.

Leaves and balls are in the way of every light: point lights, spotlights, the sun, the
sky's light, surface lights and bounced light. A lightmap that receives shadows only from
its own group (a negative `_rs`/`_receiveshadows`, other than -1) does not see them, as it
does not see worldspawn's shadows.

**Dirt and floodlight ignore them**, so the ground under a tree is not darkened twice.

The sun's share and deluxe pages need nothing of their own: a leaf's shadow is a shadow
and a ball dims light as an `alphashadow` or `lightfilter` surface does, so where the sun is
blocked or dimmed its share falls with it.

### Options

| Option | |
| --- | --- |
| `-foliagesamplesize N` | lightmaps of sample size up to `N` units are traced against the leaves (default 8; 0 takes the ball everywhere) |
| `-nofoliagegrid` | the light grid ignores the clumps |
| `-nofoliageshadows` | no leaves and no balls: LIGHT writes exactly what it writes for the map without its `foliage_clump` entities (which stay in the entity lump), and no `_foliage_rule` |

### `_foliage_rule`

When LIGHT bakes at least one clump it writes the worldspawn key `_foliage_rule` with the
rule's number, `1`, so that the game can tell that the baked shadow matches its leaves.
Otherwise (no clump, every clump left out, or `-nofoliageshadows`) it takes away any
`_foliage_rule` an earlier compile left. `-onlyents` keeps the key from the BSP, as the
light it keeps is still the BSP's.

### Cost

The leaves cost trace time where they are; the balls cost a little for every ray of a
coarse lightmap or the grid (a test against each clump's ball). In `tests/foliage_clumps.py`,
a room 768 by 384 units, at 4 units a luxel, with 100 clumps of radius 40 to 52 and density 3
(18,325 leaves) over its floor, LIGHT took about 1.5 seconds with them against 0.35 without
(`-fast`, or none), and 4.5 against 1.2 with `-samples 3 -filter -bounce 2`, on four threads.
Each leaf is two of the trace's triangles, 88 bytes each: about 3 MB for that room's
leaves, more where the trace splits them.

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
