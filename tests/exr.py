"""A small OpenEXR reader for the tests: single part scan line files, HALF or FLOAT channels,
NONE or ZIP compression. SPDX-License-Identifier: GPL-3.0-or-later."""
import struct
import zlib

COMPRESSION = {0: "NONE", 2: "ZIPS", 3: "ZIP"}
LINES_PER_BLOCK = {0: 1, 2: 1, 3: 16}


def _attributes(data):
    """The header's attributes as {name: (type, value bytes)} and the offset after the header."""
    assert data[:4] == b"\x76\x2f\x31\x01", "not an OpenEXR file"
    version = struct.unpack_from("<I", data, 4)[0]
    assert version & 0xff == 2 and not version & ~0xff, f"not a single part scan line file: {version:#x}"
    offset, attributes = 8, {}
    while data[offset]:
        name_end = data.index(b"\0", offset)
        type_end = data.index(b"\0", name_end + 1)
        size = struct.unpack_from("<i", data, type_end + 1)[0]
        value = data[type_end + 5:type_end + 5 + size]
        attributes[data[offset:name_end].decode()] = (data[name_end + 1:type_end].decode(), value)
        offset = type_end + 5 + size
    return attributes, offset + 1


def _channels(value):
    channels, offset = [], 0
    while value[offset]:
        end = value.index(b"\0", offset)
        pixel_type, linear, x_sampling, y_sampling = struct.unpack_from("<iB3xii", value, end + 1)
        channels.append((value[offset:end].decode(), pixel_type, linear, x_sampling, y_sampling))
        offset = end + 17
    assert offset == len(value) - 1, "channel list not terminated"
    return channels


def _unzip(packed, expected):
    """OpenEXR's ZIP: zlib, then undo the predictor and the even/odd byte reordering."""
    if len(packed) == expected:
        return packed
    data = bytearray(zlib.decompress(packed))
    assert len(data) == expected, (len(data), expected)
    for i in range(1, len(data)):
        data[i] = (data[i - 1] + data[i] - 128) & 0xff
    half = (len(data) + 1) // 2
    out = bytearray(len(data))
    out[0::2], out[1::2] = data[:half], data[half:]
    return bytes(out)


def read(path_or_bytes):
    """{"attributes", "channels", "compression", "line_order", "width", "height", "offsets", "pixels"}:
    pixels[y][x] a {channel: float} for each scan line in file order, y counted from the data
    window's top."""
    data = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) else open(path_or_bytes, "rb").read()
    attributes, offset = _attributes(data)
    for name in ("channels", "compression", "dataWindow", "displayWindow", "lineOrder",
                 "pixelAspectRatio", "screenWindowCenter", "screenWindowWidth"):
        assert name in attributes, f"missing attribute {name}"
    channels = _channels(attributes["channels"][1])
    compression = attributes["compression"][1][0]
    assert compression in COMPRESSION, f"compression {compression}"
    x0, y0, x1, y1 = struct.unpack("<4i", attributes["dataWindow"][1])
    width, height = x1 - x0 + 1, y1 - y0 + 1
    lines = LINES_PER_BLOCK[compression]
    blocks = (height + lines - 1) // lines
    offsets = struct.unpack_from(f"<{blocks}Q", data, offset)
    sizes = [2 if c[1] == 1 else 4 for c in channels]
    pixels = [None] * height
    for block, start in enumerate(offsets):
        y, size = struct.unpack_from("<ii", data, start)
        assert y == y0 + block * lines, (y, block)
        count = min(lines, y1 - y + 1)
        raw = _unzip(data[start + 8:start + 8 + size], count * width * sum(sizes))
        position = 0
        for line in range(count):
            row = [{} for _ in range(width)]
            for (name, pixel_type, *_), byte_size in zip(channels, sizes):
                values = struct.unpack_from(f"<{width}{'e' if pixel_type == 1 else 'f'}", raw, position)
                position += width * byte_size
                for x, value in enumerate(values):
                    row[x][name] = value
            pixels[y - y0 + line] = row
        assert position == len(raw)
    return {"attributes": attributes, "channels": channels, "compression": COMPRESSION[compression],
            "line_order": attributes["lineOrder"][1][0], "width": width, "height": height,
            "data_window": (x0, y0, x1, y1), "display_window": struct.unpack("<4i", attributes["displayWindow"][1]),
            "offsets": offsets, "pixels": pixels}


def rgb_rows(image):
    """The pixels as rows of (R, G, B) floats, first scan line first."""
    return [[(p["R"], p["G"], p["B"]) for p in row] for row in image["pixels"]]
