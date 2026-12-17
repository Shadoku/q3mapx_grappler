# The leaf rule

This is rule number 1 (`Foliage.LEAF_RULE` in the game). It says how the leaves of
a clump follow from the clump's record alone, so that the game, which draws them,
and the map compiler, which bakes their shadows, make the same leaves. Each side
writes its own code from this note; neither copies the other's. The test numbers
at the end hold both to it.

Everything here is in map space: Z up, a unit a map unit. For a clump placed in a
model (a marker), the same rule runs in the model's own space with its axes as the
map's, so the leaves do not change as the model moves.

## The record

A clump is four values:

- **middle** `(x, y, z)`: map units.
- **radius** `r`: map units, above 0. A `foliage_clump` entity's `radius` key,
  default 64.
- **density** `d`: above 0. Its `density` key, default 1.
- **colour**: three numbers 0 to 1. It plays no part in the shapes.

A clump whose radius or density is not above 0 has no leaves (the game warns).

## Arithmetic

- Every calculation on real numbers is in double precision (64-bit floating
  point). The results here are given to a thousandth of a map unit; an
  implementation in single precision should still agree to a hundredth.
- **Round** means round to the nearest whole number, a half away from nought
  (2.5 to 3, -2.5 to -3), as C's `round()`.
- Whole-number operations are on unsigned 32-bit numbers, 0 to 2^32 - 1: `+` and
  `*` are taken modulo 2^32, `xor` is bitwise exclusive or, `>> n` a logical shift
  right by n bits. A negative whole number is turned into one by taking it modulo
  2^32 (its 32-bit two's complement: -1 is 4294967295).
- pi is 3.14159265358979...; `sin`, `cos`, `sqrt` and powers are the usual
  functions in double precision.

## How many leaves

    n = max(1, round(d * 160 * (r / 64)^3))

So a clump of radius 64 and density 1 has 160 leaves, and one of radius 32 an
eighth as many: the count goes with the ball's volume.

## The hash

`M(h)`, a 32-bit mixing function, is the finaliser of MurmurHash3 (`fmix32`), by
Austin Appleby, which he placed in the public domain. In five steps:

1. `h = h xor (h >> 16)`
2. `h = h * 2246822507` (0x85EBCA6B), modulo 2^32
3. `h = h xor (h >> 13)`
4. `h = h * 3266489909` (0xC2B2AE35), modulo 2^32
5. `h = h xor (h >> 16)`

Check values: `M(0) = 0`, `M(1) = 1364076727` (0x514E28B7),
`M(305419896) = 3816608188` (305419896 is 0x12345678).

## The seed

From the middle, rounded to an eighth of a map unit:

    X = round(8 x),  Y = round(8 y),  Z = round(8 z), each taken as a 32-bit number
    s = M(X)
    s = M(s xor Y)
    s = M(s xor Z)

Two middles less than a sixteenth of a unit apart on every axis usually give the
same seed, and so the same leaves, carried with the middle.

## The values

The rule's value number k (k = 0, 1, 2, ...) is a real number from 0 up to but not
including 1:

    V(k) = M(s + (k + 1) * 2654435769)          (2654435769 is 0x9E3779B9; + and * modulo 2^32)
    u(k) = V(k) / 4294967296                     (4294967296 is 2^32)

0x9E3779B9 is the well-known step of Fibonacci hashing (2^32 over the golden
ratio). Leaf i (i = 0 to n - 1) takes the eight values `u(8 i)` to `u(8 i + 7)`,
called `u0` to `u7` below.

## Each leaf

**Its direction from the middle**, a unit vector spread evenly over the sphere:

    c = 1 - 2 u0
    a = 2 pi u1
    t = sqrt(max(0, 1 - c^2))
    o = (t cos a, t sin a, c)

**How far out**, as a share of the radius, its cube root so that the leaves fill
the ball evenly:

    f = u2^(1/3)
    place = middle + o * r * f

**Its turn**, Shoemake's uniform random rotation, as a unit quaternion
`(qx, qy, qz, qw)`:

    p = sqrt(1 - u3),  q = sqrt(u3)
    qx = p sin(2 pi u4),  qy = p cos(2 pi u4)
    qz = q sin(2 pi u5),  qw = q cos(2 pi u5)

The leaf's two axes are the quaternion's first two rotated axes, its length axis L
and its width axis W:

    L = (1 - 2 (qy^2 + qz^2),  2 (qx qy + qw qz),      2 (qx qz - qw qy))
    W = (2 (qx qy - qw qz),    1 - 2 (qx^2 + qz^2),    2 (qy qz + qw qx))

**Its size**, 0.75 to 1.25:

    size = 0.75 + 0.5 u6

**Its four corners**, a flat diamond 16 units long and 11.2 across at size 1,
about its place, in this order:

    h = 8 size          (half its length)
    w = 5.6 size        (half its width)
    corner 1 = place - h L
    corner 2 = place - w W
    corner 3 = place + h L
    corner 4 = place + w W

The leaf is the two triangles (1, 2, 3) and (1, 3, 4).

**Its pick**, `u7`, sets only how the game draws it (its colour's jitter and its
sway's phase); the compiler may ignore it. The leaf's normal as the game shades it
is `o`, out from the middle, whatever its turn.

## Test numbers

Each clump below gives its leaf count, then the four corners of its first three
leaves (i = 0, 1, 2), to a thousandth of a map unit. The seeds, for checking along
the way: clump A's is 0, B's 2571330207 and C's 841037241; B's `u(0)` is
0.986888 and C's 0.771993.

- Clump A: middle (0, 0, 0), radius 64, density 1: 160 leaves.
  - Leaf 0: (-2.210, 34.369, 0.166), (2.293, 33.779, -8.322), (6.851, 25.331, -9.053), (2.347, 25.921, -0.565)
  - Leaf 1: (34.352, 30.803, 11.621), (33.686, 38.188, 11.422), (40.287, 41.296, 10.083), (40.952, 33.911, 10.282)
  - Leaf 2: (60.337, -1.852, -4.585), (59.813, 5.888, 3.965), (49.919, 4.679, 9.791), (50.442, -3.061, 1.241)
- Clump B: middle (-1500, -600, 180), radius 40, density 2.5: 98 leaves.
  - Leaf 0: (-1502.026, -588.453, 156.644), (-1497.817, -594.805, 153.248), (-1503.108, -600.062, 149.510), (-1507.317, -593.710, 152.906)
  - Leaf 1: (-1481.974, -586.192, 196.188), (-1478.668, -575.832, 200.714), (-1466.921, -574.988, 200.693), (-1470.226, -585.347, 196.167)
  - Leaf 2: (-1485.843, -588.318, 195.378), (-1478.757, -586.339, 199.425), (-1475.531, -593.175, 203.084), (-1482.617, -595.154, 199.036)
- Clump C: middle (812.375, -96.125, -40.5), radius 24, density 0.5: 4 leaves.
  - Leaf 0: (830.478, -99.630, -54.399), (836.224, -89.999, -52.156), (828.900, -81.438, -50.192), (823.154, -91.068, -52.435)
  - Leaf 1: (789.479, -91.590, -60.218), (799.790, -90.365, -58.975), (801.746, -85.389, -49.989), (791.435, -86.614, -51.231)
  - Leaf 2: (797.443, -117.989, -39.738), (802.028, -107.694, -40.228), (810.481, -106.875, -32.803), (805.896, -117.170, -32.314)

The game's `tests/unit/test_foliage.gd` reads these lines from this note and holds
its code to them to a hundredth of a unit.

In the compiler, `tests/leaf_clumps.cpp` reads the same lines from this copy of the note
and holds `tools/quake3/q3map2/leaf_clumps.cpp` to them to a hundredth of a unit. The
note is the game's (`docs/foliage-leaf-rule.md` there), copied here unchanged apart from
this paragraph.
