// SPDX-License-Identifier: GPL-3.0-or-later
// The leaf rule held to its note (docs/FOLIAGE-LEAF-RULE.md): the hash's check values, the seeds and
// first values given along the way, and the test numbers at the note's end, read from the note itself,
// to a hundredth of a map unit. Also the soft ball's loss per unit, worked out by hand from the rule.
#include "leaf_clumps.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <numbers>
#include <string>
#include <vector>

static int failures = 0;

static void require( bool test, const std::string& what ){
	if ( !test ) { std::cerr << "failed: " << what << '\n'; ++failures; }
}

int main( int argc, char** argv ){
	using namespace leaf_clumps;
	if ( argc != 2 ) { std::cerr << "usage: leaf_clumps_test <FOLIAGE-LEAF-RULE.md>\n"; return 2; }

	require( Mix( 0 ) == 0, "M(0) = 0" );
	require( Mix( 1 ) == 1364076727u, "M(1) = 1364076727" );
	require( Mix( 305419896u ) == 3816608188u, "M(305419896) = 3816608188" );
	require( Seed( { 0, 0, 0 } ) == 0, "clump A's seed" );
	require( Seed( { -1500, -600, 180 } ) == 2571330207u, "clump B's seed" );
	require( Seed( { 812.375, -96.125, -40.5 } ) == 841037241u, "clump C's seed" );
	require( std::fabs( Value( 2571330207u, 0 ) - 0.986888 ) < 5e-7, "clump B's u(0)" );
	require( std::fabs( Value( 841037241u, 0 ) - 0.771993 ) < 5e-7, "clump C's u(0)" );
	// round() is half away from nought, and a negative number is taken modulo 2^32
	require( Seed( { -0.0625, 0, 0 } ) == Mix( Mix( Mix( 4294967295u ) ) ), "-0.5 rounds to -1" );
	require( Seed( { 0.0625, 0, 0 } ) == Mix( Mix( Mix( 1 ) ) ), "0.5 rounds to 1" );
	require( LeafCount( { { 0, 0, 0 }, 32, 1 } ) == 20, "an eighth as many at half the radius" );
	require( LeafCount( { { 0, 0, 0 }, 1, 0.001 } ) == 1, "at least one leaf" );

	// The test numbers, read from the note.
	std::ifstream note( argv[ 1 ] );
	require( bool( note ), std::string( "open " ) + argv[ 1 ] );
	std::string line;
	std::vector<Leaf> leaves;
	std::string clumpName;
	int clumps = 0, checked = 0;
	while ( std::getline( note, line ) )
	{
		char name;
		double x, y, z, radius, density;
		int count, index;
		Leaf leaf;
		auto& c = leaf.corners;
		if ( std::sscanf( line.c_str(), "- Clump %c: middle (%lf, %lf, %lf), radius %lf, density %lf: %d leaves.",
		                  &name, &x, &y, &z, &radius, &density, &count ) == 7 ) {
			const Clump clump{ { x, y, z }, radius, density };
			clumpName = std::string( 1, name );
			require( LeafCount( clump ) == count, "clump " + clumpName + "'s count" );
			leaves = Leaves( clump );
			require( int( leaves.size() ) == count, "clump " + clumpName + "'s leaves" );
			++clumps;
		}
		else if ( std::sscanf( line.c_str(), "  - Leaf %d: (%lf, %lf, %lf), (%lf, %lf, %lf), (%lf, %lf, %lf), (%lf, %lf, %lf)", &index,
		                       &c[0][0], &c[0][1], &c[0][2], &c[1][0], &c[1][1], &c[1][2],
		                       &c[2][0], &c[2][1], &c[2][2], &c[3][0], &c[3][1], &c[3][2] ) == 13 ) {
			require( index >= 0 && index < int( leaves.size() ), "a leaf of the clump" );
			if ( index < 0 || index >= int( leaves.size() ) ) continue;
			for ( int corner = 0; corner < 4; ++corner )
				for ( int axis = 0; axis < 3; ++axis ) {
					const double got = leaves[ index ].corners[ corner ][ axis ];
					if ( std::fabs( got - c[ corner ][ axis ] ) > 0.01 ) {
						char text[ 160 ];
						std::snprintf( text, sizeof( text ), "clump %s leaf %d corner %d axis %d: %.4f, the note %.3f",
						               clumpName.c_str(), index, corner + 1, axis, got, c[ corner ][ axis ] );
						require( false, text );
					}
				}
			++checked;
		}
	}
	require( clumps == 3 && checked == 9, "the note's three clumps and nine leaves were read" );

	// The ball: a leaf is 16 by 11.2 at size 1, a diamond of area 89.6 size^2; size is even on
	// 0.75..1.25, so the mean of size^2 is 49 / 48. A radius 64, density 1 clump of 160 such leaves
	// loses about 160 * 89.6 * 49 / 48 / 2 / (4 / 3 pi 64^3), 0.00666 a unit.
	const Clump a{ { 0, 0, 0 }, 64, 1 };
	const auto leavesA = Leaves( a );
	for ( const Leaf& leaf : leavesA ) {
		const double area = LeafArea( leaf );
		require( area > 89.6 * 0.5625 - 1e-6 && area < 89.6 * 1.5625 + 1e-6, "a leaf's area" );
	}
	const double expected = 160 * 89.6 * 49.0 / 48.0 / 2 / ( 4.0 / 3.0 * std::numbers::pi * 64 * 64 * 64 );
	const double extinction = BallExtinction( a, leavesA );
	require( std::fabs( extinction / expected - 1 ) < 0.05, "the ball's loss a unit near its mean" );
	std::cout << "leaf rule: " << clumps << " clumps, " << checked << " leaves checked; clump A's ball loses "
	          << extinction << " a unit (mean " << expected << ")\n";
	return failures ? 1 : 0;
}
