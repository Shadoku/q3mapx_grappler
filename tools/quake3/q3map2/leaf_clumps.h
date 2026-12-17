/* The leaf rule (docs/FOLIAGE-LEAF-RULE.md, rule 1): a foliage clump's leaves from its record.
   Self-contained so that tests/leaf_clumps.cpp can hold it to the note's numbers.
   Not the inherited q3map_foliage surface feature (surface_foliage.cpp).
   SPDX-License-Identifier: GPL-3.0-or-later */

#pragma once

#include <array>
#include <cstdint>
#include <vector>

namespace leaf_clumps
{
/* the rule's number, written to worldspawn's _foliage_rule */
constexpr int RULE = 1;

/* a clump's record in map space: radius and density above 0 */
struct Clump
{
	std::array<double, 3> middle;
	double radius;
	double density;
};

/* a leaf: a flat diamond, the triangles (0, 1, 2) and (0, 2, 3) */
struct Leaf
{
	std::array<std::array<double, 3>, 4> corners;
};

/* MurmurHash3's fmix32 */
std::uint32_t Mix( std::uint32_t h );

/* the seed from the middle rounded to an eighth of a unit */
std::uint32_t Seed( const std::array<double, 3>& middle );

/* the rule's value number k, 0 up to but not including 1 */
double Value( std::uint32_t seed, std::uint32_t k );

/* max(1, round(density * 160 * (radius / 64)^3)) */
int LeafCount( const Clump& clump );

/* every leaf of a clump, in order */
std::vector<Leaf> Leaves( const Clump& clump );

/* the area of one side of a leaf */
double LeafArea( const Leaf& leaf );

/* the soft ball that stands for the leaves: its loss of light per map unit of a ray's way through it.
   Leaves fill the ball evenly and turn every way, so on average a leaf of area A shows A / 2 to a
   ray; the clump's leaves' area over two, over the ball's volume, is the share of a ray's light
   they take per unit of way, and the light let through over a chord of length c is
   exp(-c * BallExtinction(...)). */
double BallExtinction( const Clump& clump, const std::vector<Leaf>& leaves );
}
