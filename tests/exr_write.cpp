// SPDX-License-Identifier: GPL-3.0-or-later
// The OpenEXR writer of the linear light pages: half rounding, the header's exact bytes, and
// files for tests/exr_write.py to parse with its own reader.
#include "exr_write.h"
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

static void require( bool test, const char* what ){
	if ( !test ) { std::cerr << "failed: " << what << '\n'; std::exit( 1 ); }
}

// The images tests/exr_write.py rebuilds: a tiny one, and one of several ZIP blocks with
// values over the largest half and below the smallest normal half.
static std::vector<float> tiny(){
	return { 0.0f, 0.5f, 1.0f,   2.0f, 0.25f, 3.5f,   1000.0f, 0.001f, 70000.0f,
	         -1.0f, 1.0f / 3, 65504.0f,   0.0001f, 1e-7f, 15.6f,   0.75f, 0.125f, 0.0625f };
}
static std::vector<float> big( int width, int height ){
	std::vector<float> rgb;
	for ( int y = 0; y < height; ++y ) for ( int x = 0; x < width; ++x ) {
		rgb.push_back( x * 0.37f + y * 0.011f );
		rgb.push_back( float( std::pow( 1.3, ( x + y ) % 50 ) ) * 0.001f );
		rgb.push_back( ( x * 7 + y * 13 ) % 23 == 0 ? 90000.0f : float( y ) / height );
	}
	return rgb;
}

static void save( const std::string& path, const std::vector<uint8_t>& bytes ){
	std::ofstream file( path, std::ios::binary );
	file.write( reinterpret_cast<const char*>( bytes.data() ), std::streamsize( bytes.size() ) );
	require( bool( file ), "write the test image" );
}

int main( int argc, char** argv ){
	using q3mapx::floatToHalf;
	require( floatToHalf( 0 ) == 0 && floatToHalf( -1 ) == 0 && floatToHalf( NAN ) == 0, "zero, negative, NaN" );
	require( floatToHalf( 1 ) == 0x3c00 && floatToHalf( 0.5f ) == 0x3800 && floatToHalf( 2 ) == 0x4000, "powers of two" );
	require( floatToHalf( 65504 ) == 0x7bff && floatToHalf( 65519 ) == 0x7bff, "largest half" );
	require( floatToHalf( 65520 ) == 0x7bff && floatToHalf( 1e9f ) == 0x7bff && floatToHalf( INFINITY ) == 0x7bff, "held at the largest" );
	require( floatToHalf( 1 + std::ldexp( 1.0f, -11 ) ) == 0x3c00, "a tie rounds to even (down)" );
	require( floatToHalf( 1 + 3 * std::ldexp( 1.0f, -11 ) ) == 0x3c02, "a tie rounds to even (up)" );
	require( floatToHalf( 2047 * std::ldexp( 1.0f, -11 ) ) == 0x3bff && floatToHalf( 4095 * std::ldexp( 1.0f, -12 ) ) == 0x3c00, "rounding carries into the exponent" );
	require( floatToHalf( std::ldexp( 1.0f, -14 ) ) == 0x0400, "smallest normal" );
	require( floatToHalf( std::ldexp( 1.0f, -24 ) ) == 1, "smallest subnormal" );
	require( floatToHalf( std::ldexp( 1.0f, -25 ) ) == 0, "half the smallest subnormal ties to 0" );
	require( floatToHalf( 1.5f * std::ldexp( 1.0f, -25 ) ) == 1, "over half the smallest subnormal" );
	require( floatToHalf( 3 * std::ldexp( 1.0f, -25 ) ) == 2, "a subnormal tie rounds to even" );
	require( floatToHalf( 1e-30f ) == 0, "far below" );

	// The header, byte for byte, of a 3 x 2 image without compression.
	const std::vector<float> pixels = tiny();
	const std::vector<uint8_t> none = q3mapx::encodeEXR( pixels.data(), 3, 2, false );
	std::vector<uint8_t> header = { 0x76, 0x2f, 0x31, 0x01, 2, 0, 0, 0 };
	const auto text = [&]( const char* s ){ header.insert( header.end(), s, s + std::strlen( s ) + 1 ); };
	const auto int32 = [&]( int v ){ for ( int i = 0; i < 4; ++i ) header.push_back( uint8_t( unsigned( v ) >> ( 8 * i ) ) ); };
	text( "channels" ); text( "chlist" ); int32( 55 );
	for ( const char* c : { "B", "G", "R" } ) { text( c ); int32( 1 ); int32( 0 ); int32( 1 ); int32( 1 ); }
	header.push_back( 0 );
	text( "compression" ); text( "compression" ); int32( 1 ); header.push_back( 0 );
	text( "dataWindow" ); text( "box2i" ); int32( 16 ); int32( 0 ); int32( 0 ); int32( 2 ); int32( 1 );
	text( "displayWindow" ); text( "box2i" ); int32( 16 ); int32( 0 ); int32( 0 ); int32( 2 ); int32( 1 );
	text( "lineOrder" ); text( "lineOrder" ); int32( 1 ); header.push_back( 0 );
	text( "pixelAspectRatio" ); text( "float" ); int32( 4 ); int32( 0x3f800000 );
	text( "screenWindowCenter" ); text( "v2f" ); int32( 8 ); int32( 0 ); int32( 0 );
	text( "screenWindowWidth" ); text( "float" ); int32( 4 ); int32( 0x3f800000 );
	header.push_back( 0 );
	require( none.size() > header.size() && std::equal( header.begin(), header.end(), none.begin() ), "header bytes" );
	// The offset table, then each line: its y, its size and B, G, R halves.
	const size_t table = header.size(), first = table + 16, lineBytes = 3 * 3 * 2;
	require( none.size() == first + 2 * ( 8 + lineBytes ), "file size" );
	for ( int line = 0; line < 2; ++line ) {
		const size_t at = first + line * ( 8 + lineBytes );
		uint64_t offset = 0;
		for ( int i = 0; i < 8; ++i ) offset |= uint64_t( none[ table + 8 * line + i ] ) << ( 8 * i );
		require( offset == at, "line offset" );
		require( none[at] == line && none[at + 1] == 0 && none[at + 4] == lineBytes && none[at + 5] == 0, "line y and size" );
		for ( int c = 0; c < 3; ++c ) for ( int x = 0; x < 3; ++x ) {
			const uint16_t half = floatToHalf( pixels[ ( line * 3 + x ) * 3 + ( 2 - c ) ] );
			require( none[ at + 8 + ( c * 3 + x ) * 2 ] == ( half & 255 ) && none[ at + 9 + ( c * 3 + x ) * 2 ] == ( half >> 8 ), "pixel halves" );
		}
	}
	// ZIP only changes the compression byte in the header.
	const std::vector<uint8_t> zip = q3mapx::encodeEXR( pixels.data(), 3, 2, true );
	header[ 8 + 9 + 7 + 4 + 55 + 12 + 12 + 4 ] = 3;
	require( std::equal( header.begin(), header.end(), zip.begin() ), "ZIP header bytes" );
	require( q3mapx::encodeEXR( pixels.data(), 3, 2, true ) == zip, "repeatable" );
	try { q3mapx::encodeEXR( pixels.data(), 0, 2 ); require( false, "empty image refused" ); }
	catch ( const std::invalid_argument& ) {}

	if ( argc > 1 ) {
		const std::string directory = argv[1];
		save( directory + "/tiny_none.exr", none );
		save( directory + "/tiny_zip.exr", zip );
		const std::vector<float> large = big( 37, 41 );
		save( directory + "/big_zip.exr", q3mapx::encodeEXR( large.data(), 37, 41, true ) );
		save( directory + "/big_none.exr", q3mapx::encodeEXR( large.data(), 37, 41, false ) );
	}
	std::cout << "OpenEXR half rounding, header bytes and line layout passed\n";
}
