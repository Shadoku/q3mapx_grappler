/* The leaf rule (docs/FOLIAGE-LEAF-RULE.md, rule 1), written from the note alone.
   SPDX-License-Identifier: GPL-3.0-or-later */

#include "leaf_clumps.h"

#include <algorithm>
#include <cmath>
#include <numbers>

namespace leaf_clumps
{
namespace
{
constexpr std::uint32_t STEP = 2654435769u; /* 0x9E3779B9 */

/* a real number rounded half away from nought, as a 32-bit whole number (modulo 2^32) */
std::uint32_t Whole( double value ){
	return static_cast<std::uint32_t>( static_cast<std::int64_t>( std::round( value ) ) );
}
}

std::uint32_t Mix( std::uint32_t h ){
	h ^= h >> 16;
	h *= 2246822507u;
	h ^= h >> 13;
	h *= 3266489909u;
	h ^= h >> 16;
	return h;
}

std::uint32_t Seed( const std::array<double, 3>& middle ){
	std::uint32_t s = Mix( Whole( 8 * middle[ 0 ] ) );
	s = Mix( s ^ Whole( 8 * middle[ 1 ] ) );
	return Mix( s ^ Whole( 8 * middle[ 2 ] ) );
}

double Value( std::uint32_t seed, std::uint32_t k ){
	return Mix( seed + ( k + 1 ) * STEP ) / 4294967296.0;
}

int LeafCount( const Clump& clump ){
	const double share = clump.radius / 64;
	return std::max( 1, static_cast<int>( std::round( clump.density * 160 * share * share * share ) ) );
}

std::vector<Leaf> Leaves( const Clump& clump ){
	constexpr double pi = std::numbers::pi;
	const int count = LeafCount( clump );
	const std::uint32_t seed = Seed( clump.middle );
	std::vector<Leaf> leaves( count );
	for ( int i = 0; i < count; ++i )
	{
		double u[ 8 ];
		for ( int j = 0; j < 8; ++j )
			u[ j ] = Value( seed, static_cast<std::uint32_t>( 8 * i + j ) );

		/* direction from the middle and how far out */
		const double c = 1 - 2 * u[ 0 ];
		const double a = 2 * pi * u[ 1 ];
		const double t = std::sqrt( std::max( 0.0, 1 - c * c ) );
		const double out[ 3 ] = { t * std::cos( a ), t * std::sin( a ), c };
		const double far = clump.radius * std::cbrt( u[ 2 ] );
		double place[ 3 ];
		for ( int k = 0; k < 3; ++k )
			place[ k ] = clump.middle[ k ] + out[ k ] * far;

		/* turn: Shoemake's uniform random rotation */
		const double p = std::sqrt( 1 - u[ 3 ] ), q = std::sqrt( u[ 3 ] );
		const double qx = p * std::sin( 2 * pi * u[ 4 ] ), qy = p * std::cos( 2 * pi * u[ 4 ] );
		const double qz = q * std::sin( 2 * pi * u[ 5 ] ), qw = q * std::cos( 2 * pi * u[ 5 ] );
		const double length[ 3 ] = { 1 - 2 * ( qy * qy + qz * qz ), 2 * ( qx * qy + qw * qz ), 2 * ( qx * qz - qw * qy ) };
		const double width[ 3 ] = { 2 * ( qx * qy - qw * qz ), 1 - 2 * ( qx * qx + qz * qz ), 2 * ( qy * qz + qw * qx ) };

		/* size and corners */
		const double size = 0.75 + 0.5 * u[ 6 ];
		const double h = 8 * size, w = 5.6 * size;
		for ( int k = 0; k < 3; ++k )
		{
			leaves[ i ].corners[ 0 ][ k ] = place[ k ] - h * length[ k ];
			leaves[ i ].corners[ 1 ][ k ] = place[ k ] - w * width[ k ];
			leaves[ i ].corners[ 2 ][ k ] = place[ k ] + h * length[ k ];
			leaves[ i ].corners[ 3 ][ k ] = place[ k ] + w * width[ k ];
		}
	}
	return leaves;
}

double LeafArea( const Leaf& leaf ){
	/* a diamond: half the product of its diagonals, which cross at right angles */
	double along = 0, across = 0;
	for ( int k = 0; k < 3; ++k )
	{
		along += ( leaf.corners[ 2 ][ k ] - leaf.corners[ 0 ][ k ] ) * ( leaf.corners[ 2 ][ k ] - leaf.corners[ 0 ][ k ] );
		across += ( leaf.corners[ 3 ][ k ] - leaf.corners[ 1 ][ k ] ) * ( leaf.corners[ 3 ][ k ] - leaf.corners[ 1 ][ k ] );
	}
	return 0.5 * std::sqrt( along * across );
}

double BallExtinction( const Clump& clump, const std::vector<Leaf>& leaves ){
	double area = 0;
	for ( const Leaf& leaf : leaves )
		area += LeafArea( leaf );
	const double volume = 4.0 / 3.0 * std::numbers::pi * clump.radius * clump.radius * clump.radius;
	return 0.5 * area / volume;
}
}
