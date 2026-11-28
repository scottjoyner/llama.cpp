#!/usr/bin/env python3

# Hermetic tests for quantization type metadata and shape conversion.
# Uses synthetic shapes only - no GGUF files, no native libggml, no inference.

from __future__ import annotations

import pytest

from gguf.constants import GGML_QUANT_SIZES, GGMLQuantizationType
from gguf.quants import quant_shape_from_byte_shape, quant_shape_to_byte_shape


ALL_TYPES = tuple(GGMLQuantizationType)


@pytest.mark.parametrize("qtype", ALL_TYPES, ids=lambda t: t.name)
def test_every_quant_type_has_valid_sizes(qtype: GGMLQuantizationType) -> None:
    # The reader and writer index GGML_QUANT_SIZES with every enum value; a
    # newly added GGMLQuantizationType without an entry must be caught here.
    assert qtype in GGML_QUANT_SIZES
    block_size, type_size = GGML_QUANT_SIZES[qtype]
    assert isinstance(block_size, int) and block_size > 0
    assert isinstance(type_size, int) and type_size > 0

    # name/value mapping must round-trip for every member
    assert GGMLQuantizationType(qtype.value) is qtype
    assert GGMLQuantizationType[qtype.name] is qtype


def test_quant_type_values_are_stable() -> None:
    # These numeric values are the on-disk GGUF encoding; changing them would
    # silently misread tensors.
    expected = {
        "F32": 0, "F16": 1, "Q4_0": 2, "Q4_1": 3,
        "Q5_0": 6, "Q5_1": 7, "Q8_0": 8, "Q8_1": 9,
        "Q2_K": 10, "Q3_K": 11, "Q4_K": 12, "Q5_K": 13,
        "Q6_K": 14, "Q8_K": 15,
        "IQ2_XXS": 16, "IQ2_XS": 17, "IQ3_XXS": 18, "IQ1_S": 19,
        "IQ4_NL": 20, "IQ3_S": 21, "IQ2_S": 22, "IQ4_XS": 23,
        "I8": 24, "I16": 25, "I32": 26, "I64": 27, "F64": 28,
        "IQ1_M": 29, "BF16": 30,
        "TQ1_0": 34, "TQ2_0": 35, "MXFP4": 39, "NVFP4": 40,
        "Q1_0": 41, "Q2_0": 42,
    }
    assert {t.name: t.value for t in ALL_TYPES} == expected
    # 4 and 5 are retired legacy values and must not be silently accepted
    for retired in (4, 5):
        with pytest.raises(ValueError):
            GGMLQuantizationType(retired)


@pytest.mark.parametrize("qtype", ALL_TYPES, ids=lambda t: t.name)
def test_shape_conversion_round_trip(qtype: GGMLQuantizationType) -> None:
    block_size, type_size = GGML_QUANT_SIZES[qtype]
    for shape in ((3 * block_size,), (2, 3 * block_size), (2, 3, 3 * block_size)):
        byte_shape = quant_shape_to_byte_shape(shape, qtype)
        assert byte_shape == (*shape[:-1], 3 * type_size)
        assert quant_shape_from_byte_shape(byte_shape, qtype) == shape


@pytest.mark.parametrize("qtype", [t for t in ALL_TYPES if GGML_QUANT_SIZES[t][0] > 1], ids=lambda t: t.name)
def test_to_byte_shape_rejects_unaligned_rows(qtype: GGMLQuantizationType) -> None:
    block_size = GGML_QUANT_SIZES[qtype][0]
    bad_row = block_size - 1
    with pytest.raises(ValueError, match=qtype.name):
        quant_shape_to_byte_shape((bad_row,), qtype)
    with pytest.raises(ValueError, match=qtype.name):
        quant_shape_to_byte_shape((2, block_size + 1), qtype)


@pytest.mark.parametrize("qtype", [t for t in ALL_TYPES if GGML_QUANT_SIZES[t][1] > 1], ids=lambda t: t.name)
def test_from_byte_shape_rejects_unaligned_rows(qtype: GGMLQuantizationType) -> None:
    type_size = GGML_QUANT_SIZES[qtype][1]
    bad_row = type_size - 1
    with pytest.raises(ValueError, match=qtype.name):
        quant_shape_from_byte_shape((bad_row,), qtype)
    with pytest.raises(ValueError, match=qtype.name):
        quant_shape_from_byte_shape((2, type_size + 1), qtype)
