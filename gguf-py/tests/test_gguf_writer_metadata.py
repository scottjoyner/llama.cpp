#!/usr/bin/env python3

"""Hermetic GGUFWriter metadata tests.

The writer emits into an in-memory BytesIO and GGUFReader is pointed at those
same bytes through a tiny ``np.memmap`` stand-in. No model files, downloads or
inference are involved, and the tests stay clear of quant-shape/reader
validation covered by ``test_quants.py`` and ``test_gguf_reader_validation.py``.
"""

import io
import struct

import numpy as np
import pytest

from gguf.constants import GGUFEndian, GGUFValueType
from gguf.gguf_reader import GGUFReader
from gguf.gguf_writer import GGUFWriter, WriterState


def _writer(**kwargs):
    return GGUFWriter(None, arch="test", **kwargs)


def _serialize_kv(writer):
    """Drive the writer state machine into a BytesIO and return the bytes."""
    buf = io.BytesIO()
    writer.fout = [buf]  # type: ignore[assignment]
    writer.state = WriterState.EMPTY  # open_output_file() is a no-op in this state
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_ti_data_to_file()
    return buf.getvalue()


def _read(monkeypatch, data):
    # GGUFReader memmaps a path; a uint8 view of the buffer behaves identically
    # for read-only access and keeps the test entirely in memory.
    monkeypatch.setattr(np, "memmap", lambda path, mode="r": np.frombuffer(data, dtype=np.uint8))
    return GGUFReader("in-memory")


def _skip_string(data, off, endian="<"):
    (n,) = struct.unpack_from(endian + "Q", data, off)
    return off + 8 + n


def _skip_arch(data, endian="<"):
    # general.architecture is always added by GGUFWriter.__init__: key, value
    # type tag (u32) and the value string.
    off = _skip_string(data, 24, endian) + 4
    return _skip_string(data, off, endian)


def test_scalar_metadata_round_trip(monkeypatch):
    expected = {
        "u8": (GGUFValueType.UINT8, 255),
        "i8": (GGUFValueType.INT8, -128),
        "u16": (GGUFValueType.UINT16, 65535),
        "i16": (GGUFValueType.INT16, -32768),
        "u32": (GGUFValueType.UINT32, 2**32 - 1),
        "i32": (GGUFValueType.INT32, -(2**31)),
        "f32": (GGUFValueType.FLOAT32, 1.5),
        "u64": (GGUFValueType.UINT64, 2**64 - 1),
        "i64": (GGUFValueType.INT64, -(2**63)),
        "f64": (GGUFValueType.FLOAT64, -0.125),
        "yes": (GGUFValueType.BOOL, True),
        "no": (GGUFValueType.BOOL, False),
        "text": (GGUFValueType.STRING, "héllo 🎉"),
    }
    writer = _writer()
    for key, (vtype, val) in expected.items():
        writer.add_key_value(key, val, vtype)

    data = _serialize_kv(writer)
    assert struct.unpack_from("<QQ", data, 8) == (0, len(expected) + 1)
    reader = _read(monkeypatch, data)
    for key, (vtype, val) in expected.items():
        field = reader.get_field(key)
        assert field is not None
        assert field.types == [vtype]
        assert field.contents() == val


def test_array_metadata_round_trip(monkeypatch):
    writer = _writer()
    writer.add_array("ints", [3, -1, 7])
    writer.add_array("floats", [1.5, -2.25])
    writer.add_array("bools", [True, False, True])
    writer.add_array("strs", ["a", "héllo"])
    writer.add_key_value("u8s", [0, 255], GGUFValueType.ARRAY, sub_type=GGUFValueType.UINT8)
    writer.add_key_value("u64s", [1, 2**40], GGUFValueType.ARRAY, sub_type=GGUFValueType.UINT64)

    reader = _read(monkeypatch, _serialize_kv(writer))
    expected = {
        "ints": (GGUFValueType.INT32, [3, -1, 7]),
        "floats": (GGUFValueType.FLOAT32, [1.5, -2.25]),
        "bools": (GGUFValueType.BOOL, [True, False, True]),
        "strs": (GGUFValueType.STRING, ["a", "héllo"]),
        "u8s": (GGUFValueType.UINT8, [0, 255]),
        "u64s": (GGUFValueType.UINT64, [1, 2**40]),
    }
    for key, (subtype, vals) in expected.items():
        field = reader.get_field(key)
        assert field is not None
        assert field.types == [GGUFValueType.ARRAY, subtype]
        assert field.contents() == vals


def test_bool_scalar_encodes_exactly_one_byte():
    writer = _writer()
    writer.add_bool("flag", True)

    data = _serialize_kv(writer)
    off = _skip_string(data, _skip_arch(data))  # "flag" key
    (vtype,) = struct.unpack_from("<I", data, off)
    assert vtype == GGUFValueType.BOOL
    off += 4
    assert data[off] == 1
    assert off + 1 == len(data)  # no padding or extra bytes after a bool value


def test_array_header_encodes_subtype_and_count():
    writer = _writer()
    writer.add_array("nums", [10, 20, 30])

    data = _serialize_kv(writer)
    off = _skip_string(data, _skip_arch(data))  # "nums" key
    (vtype,) = struct.unpack_from("<I", data, off)
    assert vtype == GGUFValueType.ARRAY
    off += 4
    (subtype,) = struct.unpack_from("<I", data, off)
    assert subtype == GGUFValueType.INT32
    off += 4
    (count,) = struct.unpack_from("<Q", data, off)
    assert count == 3
    off += 8
    assert struct.unpack_from("<iii", data, off) == (10, 20, 30)
    assert off + 12 == len(data)


def test_invalid_arrays_rejected_at_serialization():
    for value, match in [
        ([1, "two"], "same type"),
        ([], "Empty array"),
        (5, "expecting sequence"),
    ]:
        writer = _writer()
        writer.add_key_value("bad", value, GGUFValueType.ARRAY)
        with pytest.raises(ValueError, match=match):
            _serialize_kv(writer)


def test_add_array_drops_empty_sequence(monkeypatch):
    writer = _writer()
    writer.add_array("empty", [])

    data = _serialize_kv(writer)
    assert struct.unpack_from("<QQ", data, 8)[1] == 1  # only general.architecture
    assert _read(monkeypatch, data).get_field("empty") is None


def test_duplicate_key_overwrites_value(monkeypatch):
    writer = _writer()
    writer.add_uint32("dup", 1)
    writer.add_uint32("dup", 2)

    data = _serialize_kv(writer)
    assert struct.unpack_from("<QQ", data, 8) == (0, 2)
    assert _read(monkeypatch, data).get_field("dup").contents() == 2


def test_duplicate_tensor_name_rejected():
    writer = _writer()
    writer.add_tensor_info("blk.0.weight", (4, 4), np.dtype(np.float32), 64)
    with pytest.raises(ValueError, match="Duplicated tensor name"):
        writer.add_tensor_info("blk.0.weight", (4, 4), np.dtype(np.float32), 64)


def test_big_endian_metadata_round_trip(monkeypatch):
    writer = GGUFWriter(None, arch="be", endianess=GGUFEndian.BIG)
    writer.add_uint64("max", 2**64 - 1)
    writer.add_bool("flag", True)
    writer.add_array("ints", [1, 2, 3])

    data = _serialize_kv(writer)
    assert data[:4] == b"GGUF"
    reader = _read(monkeypatch, data)
    assert reader.endianess == GGUFEndian.BIG
    assert reader.get_field("max").contents() == 2**64 - 1
    assert reader.get_field("flag").contents() is True
    field = reader.get_field("ints")
    assert field.types == [GGUFValueType.ARRAY, GGUFValueType.INT32]
    assert field.contents() == [1, 2, 3]
