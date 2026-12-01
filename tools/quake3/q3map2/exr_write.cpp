// SPDX-License-Identifier: GPL-3.0-or-later
// The linear light pages' writer: the smallest OpenEXR file the format allows for an RGB half
// image, written here so that no OpenEXR library is needed (zlib only).
#include "exr_write.h"
#include <algorithm>
#include <bit>
#include <cstring>
#include <stdexcept>
#include <string>
#include <zlib.h>

namespace q3mapx {
namespace {
void put32( std::vector<uint8_t>& out, uint32_t value ){
	for ( int i = 0; i < 4; ++i ) out.push_back( uint8_t( value >> ( 8 * i ) ) );
}
void putFloat( std::vector<uint8_t>& out, float value ){
	put32( out, std::bit_cast<uint32_t>( value ) );
}
void attribute( std::vector<uint8_t>& out, const char* name, const char* type, const std::vector<uint8_t>& value ){
	out.insert( out.end(), name, name + std::strlen( name ) + 1 );
	out.insert( out.end(), type, type + std::strlen( type ) + 1 );
	put32( out, uint32_t( value.size() ) );
	out.insert( out.end(), value.begin(), value.end() );
}
} // namespace

uint16_t floatToHalf( float value ){
	if ( !( value > 0 ) ) return 0;                       // negative, zero and NaN
	if ( value >= 65504.0f ) return 0x7bff;               // held at the largest half
	const uint32_t bits = std::bit_cast<uint32_t>( value );
	const int exponent = int( bits >> 23 ) - 127;
	uint32_t mantissa = bits & 0x7fffff;
	if ( exponent < -24 ) {                               // under half the smallest subnormal, or at it
		return exponent == -25 && mantissa != 0 ? 1 : 0;
	}
	if ( exponent < -14 ) {                               // subnormal half
		mantissa |= 0x800000;
		const int shift = -1 - exponent;                  // 14 to 23 bits more than a normal's 13
		uint32_t half = mantissa >> shift;
		const uint32_t rest = mantissa & ( ( 1u << shift ) - 1 ), midpoint = 1u << ( shift - 1 );
		if ( rest > midpoint || ( rest == midpoint && ( half & 1 ) ) ) ++half;
		return uint16_t( half );
	}
	uint32_t half = uint32_t( exponent + 15 ) << 10 | mantissa >> 13;
	const uint32_t rest = mantissa & 0x1fff;
	if ( rest > 0x1000 || ( rest == 0x1000 && ( half & 1 ) ) ) ++half; // may carry into the exponent
	return half > 0x7bff ? 0x7bff : uint16_t( half );
}

std::vector<uint8_t> encodeEXR( const float* rgb, int width, int height, bool zip ){
	if ( width <= 0 || height <= 0 ) throw std::invalid_argument( "OpenEXR image must not be empty" );
	const int linesPerBlock = zip ? 16 : 1;
	const int blocks = ( height + linesPerBlock - 1 ) / linesPerBlock;

	std::vector<uint8_t> out = { 0x76, 0x2f, 0x31, 0x01 };
	put32( out, 2 );                                      // version 2, single part scan lines

	std::vector<uint8_t> value;
	for ( const char* channel : { "B", "G", "R" } ) {    // the format requires alphabetical order
		value.push_back( uint8_t( channel[0] ) ); value.push_back( 0 );
		put32( value, 1 );                                // HALF
		put32( value, 0 );                                // pLinear 0 and three reserved bytes
		put32( value, 1 ); put32( value, 1 );             // x and y sampling
	}
	value.push_back( 0 );
	attribute( out, "channels", "chlist", value );
	attribute( out, "compression", "compression", { uint8_t( zip ? 3 : 0 ) } );
	value.clear(); put32( value, 0 ); put32( value, 0 ); put32( value, width - 1 ); put32( value, height - 1 );
	attribute( out, "dataWindow", "box2i", value );
	attribute( out, "displayWindow", "box2i", value );
	attribute( out, "lineOrder", "lineOrder", { 0 } );   // INCREASING_Y
	value.clear(); putFloat( value, 1 );
	attribute( out, "pixelAspectRatio", "float", value );
	value.clear(); putFloat( value, 0 ); putFloat( value, 0 );
	attribute( out, "screenWindowCenter", "v2f", value );
	value.clear(); putFloat( value, 1 );
	attribute( out, "screenWindowWidth", "float", value );
	out.push_back( 0 );                                   // end of the header

	const size_t tableAt = out.size();
	out.resize( out.size() + 8 * size_t( blocks ) );      // the offset table, filled below

	std::vector<uint8_t> raw, ordered, packed;
	for ( int block = 0; block < blocks; ++block ) {
		const int first = block * linesPerBlock, count = std::min( linesPerBlock, height - first );
		raw.clear();
		for ( int y = first; y < first + count; ++y ) {
			for ( int channel : { 2, 1, 0 } ) {             // B, G, R of each line in turn
				for ( int x = 0; x < width; ++x ) {
					const uint16_t half = floatToHalf( rgb[ ( size_t( y ) * width + x ) * 3 + channel ] );
					raw.push_back( uint8_t( half ) ); raw.push_back( uint8_t( half >> 8 ) );
				}
			}
		}
		const std::vector<uint8_t>* data = &raw;
		if ( zip ) {
			// Even bytes then odd bytes, then each byte as the difference from the one before.
			ordered.resize( raw.size() );
			const size_t half = ( raw.size() + 1 ) / 2;
			for ( size_t i = 0; i < raw.size(); ++i ) ordered[ ( i & 1 ) ? half + i / 2 : i / 2 ] = raw[i];
			for ( size_t i = ordered.size() - 1; i > 0; --i ) ordered[i] = uint8_t( int( ordered[i] ) - ordered[i - 1] + 128 + 256 );
			uLongf size = compressBound( uLong( ordered.size() ) );
			packed.resize( size );
			if ( compress2( packed.data(), &size, ordered.data(), uLong( ordered.size() ), Z_DEFAULT_COMPRESSION ) != Z_OK )
				throw std::runtime_error( "OpenEXR block compression failed" );
			packed.resize( size );
			if ( packed.size() < raw.size() ) data = &packed; // otherwise stored as it is, as the format allows
		}
		const uint64_t at = out.size();
		for ( int i = 0; i < 8; ++i ) out[ tableAt + 8 * size_t( block ) + i ] = uint8_t( at >> ( 8 * i ) );
		put32( out, uint32_t( first ) );
		put32( out, uint32_t( data->size() ) );
		out.insert( out.end(), data->begin(), data->end() );
	}
	return out;
}
} // namespace q3mapx
