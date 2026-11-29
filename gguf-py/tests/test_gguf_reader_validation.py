import struct
import numpy as np
import pytest

from gguf.gguf_reader import GGUFReader


def _write_gguf(path, n_dims_field, dims):
    buf = b'GGUF' + struct.pack('<IQQ', 3, 1, 0)  # version 3, 1 tensor, 0 kv
    name = b'bad_tensor'
    buf += struct.pack('<Q', len(name)) + name
    buf += struct.pack('<I', n_dims_field)
    for d in dims:
        buf += struct.pack('<Q', d)
    buf += struct.pack('<I', 0)  # dtype F32
    buf += struct.pack('<Q', 0)  # tensor offset
    buf += b'\x00' * 64
    path.write_bytes(buf)


def test_n_dims_upper_bound(tmp_path):
    # crafted file claims 1_000_000 dims; must be rejected, not read past EOF
    p = tmp_path / 'evil_ndims.gguf'
    _write_gguf(p, 1_000_000, [1] * 8)
    with pytest.raises(ValueError, match='exceeds GGML_MAX_DIMS'):
        GGUFReader(p)


def test_dims_product_no_uint64_wraparound(tmp_path):
    # dims whose true product overflows uint64; np.prod would wrap to 4 and
    # silently pass an undersized read. The reader must not accept it.
    dims = [4194305, 4194305, 211106198978564]
    assert int(np.prod(np.array(dims, dtype=np.uint64))) == 4  # the wrap bug
    p = tmp_path / 'evil_overflow.gguf'
    _write_gguf(p, len(dims), dims)
    with pytest.raises(ValueError):
        GGUFReader(p)


def test_tensor_data_offset_past_eof(tmp_path):
    # A bogus tensor offset must be rejected explicitly instead of yielding a
    # truncated (or empty) memmap view of the tensor.
    p = tmp_path / 'evil_offset.gguf'
    _write_gguf(p, 1, [1])
    data = bytearray(p.read_bytes())
    struct.pack_into('<Q', data, data.index(b'bad_tensor') + len(b'bad_tensor') + 4 + 8 + 4, 1 << 40)
    p.write_bytes(data)
    with pytest.raises(ValueError, match='exceeds file size'):
        GGUFReader(p)


def test_valid_tensor_data_is_readable(tmp_path):
    # The range check must not reject well-formed GGUF files.
    from gguf.gguf_writer import GGUFWriter
    from gguf.constants import GGMLQuantizationType

    p = tmp_path / 'valid.gguf'
    writer = GGUFWriter(p, 'test')
    writer.add_tensor('weights', np.array([1.0, 2.0], dtype=np.float32))
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()

    reader = GGUFReader(p)
    assert len(reader.tensors) == 1
    assert reader.tensors[0].tensor_type == GGMLQuantizationType.F32
    np.testing.assert_array_equal(reader.tensors[0].data, [1.0, 2.0])


def test_truncated_header_is_rejected(tmp_path):
    # A truncated header must fail with a clear error instead of a clamped read.
    p = tmp_path / 'truncated.gguf'
    p.write_bytes(b'GGUF' + struct.pack('<I', 3))
    with pytest.raises(ValueError, match='exceeds file size'):
        GGUFReader(p)


def test_quantized_row_size_not_block_aligned(tmp_path):
    # A Q4_0 row of 33 elements cannot be valid; the reader must reject it.
    from gguf.constants import GGMLQuantizationType

    p = tmp_path / 'bad_q4.gguf'
    buf = b'GGUF' + struct.pack('<IQQ', 3, 1, 0)
    name = b'bad_q4'
    buf += struct.pack('<Q', len(name)) + name
    buf += struct.pack('<I', 1) + struct.pack('<Q', 33)
    buf += struct.pack('<I', GGMLQuantizationType.Q4_0)
    buf += struct.pack('<Q', 0)
    buf += b'\x00' * 64
    p.write_bytes(buf)
    with pytest.raises(ValueError, match='block size'):
        GGUFReader(p)


def test_valid_quantized_tensor_is_readable(tmp_path):
    # The new bounds check must not reject a well-formed quantized tensor.
    from gguf.constants import GGML_QUANT_SIZES, GGMLQuantizationType
    from gguf.gguf_writer import GGUFWriter

    block_size, type_size = GGML_QUANT_SIZES[GGMLQuantizationType.Q4_0]
    p = tmp_path / 'valid_q4.gguf'
    writer = GGUFWriter(p, 'test')
    writer.add_tensor('q4', np.zeros((type_size,), dtype=np.uint8), raw_dtype=GGMLQuantizationType.Q4_0)
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()

    reader = GGUFReader(p)
    assert len(reader.tensors) == 1
    tensor = reader.tensors[0]
    assert tensor.tensor_type == GGMLQuantizationType.Q4_0
    assert tensor.n_elements == block_size
    assert tensor.data.shape == (type_size,)
