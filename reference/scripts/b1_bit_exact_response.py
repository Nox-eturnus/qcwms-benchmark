"""Phase B1 bit-exact horizontal/vertical response reference (CLASSICAL-EXACT).

The frozen A2 contract in ``algorithm_spec.md`` is the sole mathematical
authority. This module implements exact H/V responses only; it does not
implement the B2 maxima-chain predicate, thresholds, scores, marks, or the
B4 optimized/cached comparator. There is no diagonal primary channel:
diagonal structure is observed only through its H/V projections.

Frozen support (scale ``j >= 1``, ``h = 2**(j-1)``):

```text
row_all(j)      = [-h, h)
col_all(j)      = [-h, h)
negative_half   = [-h, 0)
positive_half   = [0, h)
```

The central address ``x = (r, c)`` is the first row/column of the positive
half. For H, rows use ``row_all`` with columns ``negative_half`` (left) and
``positive_half`` (right). For V, rows use ``negative_half`` (top) and
``positive_half`` (bottom) with columns ``col_all``. Each half holds exactly
``n_half(j) = 2**(2*j-1)`` samples counted with multiplicity after
reflection. Signed and magnitude responses are ``C_H = left - right``,
``C_V = top - bottom``, and ``A = abs(C)``.

Reflection is edge-inclusive symmetric reflection with period ``2L``,
applied independently per axis exactly as A2::

    reflect_L(q) = t               if 0 <= t < L
                   2*L - 1 - t     if L <= t < 2*L

where ``t = q mod (2*L)`` is the canonical nonnegative remainder. It is
defined for ``L = 1`` and arbitrarily distant raw coordinates. Wraparound,
zero padding, clipping, support truncation, decimation, subpixel shifts,
and diagonal channels are forbidden.

Image domain (A2): a nonempty rectangular two-dimensional image of Python
integers (booleans rejected) with bit depth ``b >= 1`` and every sample in
``[0, 2**b - 1]``. Malformed shapes, floats, booleans, negatives, and
values above the declared bit depth raise explicit exceptions; invalid
input is never coerced or clipped.

Arithmetic is mathematically bit-exact over Python integers: half sums,
signed differences, and magnitudes never overflow, saturate, wrap, or
reduce modulo a machine dtype. Results remain correct beyond the signed
64-bit accumulator range. Performance is secondary; this is the direct
reference, not B4.

Logical widths ``half_sum_width(j,b) = b + 2*j - 1``,
``signed_response_width(j,b) = b + 2*j``, and
``magnitude_width(j,b) = b + 2*j - 1`` are exact role widths from A2. They
are logical provisioning widths, not permission to wrap arithmetic at
those widths.

Public API::

    reflect_index(q, length)
    half_sample_count(j)
    half_sum_width(j, b)
    signed_response_width(j, b)
    magnitude_width(j, b)
    bit_exact_responses(image, bit_depth, scales)

``bit_exact_responses`` accepts a rectangular ``H x W`` nested
list/tuple of Python integers, a positive integer ``bit_depth``, and one
or more positive integer scales. It returns, for every requested scale, a
mapping ``{j: {"H": {...}, "V": {...}}}`` where each orientation mapping
holds four full undecimated ``H x W`` nested lists of Python integers:
``negative_sum``, ``positive_sum``, ``signed_response``, and
``magnitude``. For H, ``negative_sum`` is the left half and
``positive_sum`` is the right half; for V, ``negative_sum`` is the top
half and ``positive_sum`` is the bottom half. ``maps[r][c]`` corresponds
to central address ``(r, c)`` on the original lattice.

This module is independent of the private A7 pilot response helpers and
never imports ``scripts.a7_development_pilot``. Only the Python standard
library is used.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

__all__ = [
    "half_sample_count",
    "half_sum_width",
    "magnitude_width",
    "reflect_index",
    "signed_response_width",
    "bit_exact_responses",
]


def _require_strict_int(value: Any, label: str) -> int:
    """Return ``value`` if it is exactly ``int`` (booleans rejected)."""
    if type(value) is not int:
        raise TypeError(
            f"{label} must be an integer (booleans and non-integers rejected); "
            f"got {type(value).__name__}"
        )
    return value


def reflect_index(q: int, length: int) -> int:
    """Reflect raw coordinate ``q`` onto axis ``[0, length)`` per frozen A2.

    Args:
        q: Raw integer coordinate (any magnitude, negative allowed).
        length: Axis length ``L >= 1``.

    Returns:
        Valid coordinate in ``[0, length)`` using edge-inclusive symmetric
        reflection with period ``2L``.

    Raises:
        TypeError: If ``q`` or ``length`` is not exactly ``int``.
        ValueError: If ``length`` is less than one.
    """
    _require_strict_int(q, "q")
    _require_strict_int(length, "length")
    if length < 1:
        raise ValueError(f"length must be positive; got {length}")
    t = q % (2 * length)
    if t < length:
        return t
    return 2 * length - 1 - t


def _require_scale(value: Any) -> int:
    _require_strict_int(value, "scale")
    if value < 1:
        raise ValueError(f"scale must be a positive integer; got {value}")
    return value


def _require_bit_depth(value: Any) -> int:
    _require_strict_int(value, "bit_depth")
    if value < 1:
        raise ValueError(f"bit_depth must be a positive integer; got {value}")
    return value


def half_sample_count(j: int) -> int:
    """Return frozen ``n_half(j) = 2**(2*j-1)`` samples per half support.

    Raises:
        TypeError: If ``j`` is not exactly ``int``.
        ValueError: If ``j`` is less than one.
    """
    _require_scale(j)
    return 1 << (2 * j - 1)


def half_sum_width(j: int, b: int) -> int:
    """Return frozen logical ``half_sum_width(j,b) = b + 2*j - 1``.

    This is a logical provisioning width, not permission to wrap
    arithmetic. All sums in this module use exact Python integers.

    Raises:
        TypeError: If ``j`` or ``b`` is not exactly ``int``.
        ValueError: If ``j`` or ``b`` is less than one.
    """
    _require_scale(j)
    _require_bit_depth(b)
    return b + 2 * j - 1


def signed_response_width(j: int, b: int) -> int:
    """Return frozen logical ``signed_response_width(j,b) = b + 2*j``.

    This is a logical provisioning width, not permission to wrap
    arithmetic. All differences in this module use exact Python integers.

    Raises:
        TypeError: If ``j`` or ``b`` is not exactly ``int``.
        ValueError: If ``j`` or ``b`` is less than one.
    """
    _require_scale(j)
    _require_bit_depth(b)
    return b + 2 * j


def magnitude_width(j: int, b: int) -> int:
    """Return frozen logical ``magnitude_width(j,b) = b + 2*j - 1``.

    This is a logical provisioning width, not permission to wrap
    arithmetic. All magnitudes in this module use exact Python integers.

    Raises:
        TypeError: If ``j`` or ``b`` is not exactly ``int``.
        ValueError: If ``j`` or ``b`` is less than one.
    """
    _require_scale(j)
    _require_bit_depth(b)
    return b + 2 * j - 1


def _normalize_scales(scales: Any) -> tuple[int, ...]:
    """Validate ``scales`` and return deduplicated ascending scale tuple."""
    if type(scales) is int:
        _require_scale(scales)
        return (scales,)
    if isinstance(scales, (str, bytes, bytearray, dict)):
        raise TypeError(
            "scales must be a positive integer or an iterable of positive "
            f"integers; got {type(scales).__name__}"
        )
    if not isinstance(scales, Iterable):
        raise TypeError(
            "scales must be a positive integer or an iterable of positive "
            f"integers; got {type(scales).__name__}"
        )
    collected: list[int] = []
    for entry in scales:  # type: ignore[union-attr]
        _require_scale(entry)
        collected.append(entry)
    if not collected:
        raise ValueError("scales must contain at least one positive integer")
    return tuple(sorted(set(collected)))


def _validate_image(image: Any, bit_depth: int) -> tuple[list[list[int]], int, int]:
    """Validate the A2 image domain and return a normalised copy plus shape.

    Args:
        image: Nested list/tuple with ``H >= 1`` rows and ``W >= 1``
            columns of Python integers.
        bit_depth: Already-validated positive integer ``b``.

    Returns:
        Tuple ``(rows, height, width)`` where ``rows`` is a deep
        list-of-lists copy of Python integers.

    Raises:
        TypeError: For non-sequence images/rows or non-integer samples
            (including booleans and floats).
        ValueError: For empty, ragged, or out-of-range images.
    """
    if isinstance(image, (str, bytes, bytearray)):
        raise TypeError("image must be a nonempty rectangular sequence of rows")
    if not isinstance(image, (list, tuple)):
        raise TypeError("image must be a nonempty rectangular sequence of rows")
    if len(image) == 0:
        raise ValueError("image must contain at least one row")
    normalised: list[list[int]] = []
    width: int | None = None
    maximum = (1 << bit_depth) - 1
    for row_index, row in enumerate(image):
        if isinstance(row, (str, bytes, bytearray)):
            raise TypeError(f"image row {row_index} must be a sequence of integers")
        if not isinstance(row, (list, tuple)):
            raise TypeError(f"image row {row_index} must be a sequence of integers")
        if len(row) == 0:
            raise ValueError(f"image row {row_index} must contain at least one sample")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ValueError(
                "image must be rectangular; "
                f"row 0 has width {width} but row {row_index} has width {len(row)}"
            )
        clean_row: list[int] = []
        for column_index, sample in enumerate(row):
            if type(sample) is not int:
                raise TypeError(
                    f"image sample at ({row_index},{column_index}) must be an "
                    f"integer (booleans/floats rejected); got {type(sample).__name__}"
                )
            if sample < 0 or sample > maximum:
                raise ValueError(
                    f"image sample at ({row_index},{column_index})={sample} "
                    f"outside declared bit-depth range [0, {maximum}] for b={bit_depth}"
                )
            clean_row.append(sample)
        normalised.append(clean_row)
    assert width is not None
    return normalised, len(normalised), width


def bit_exact_responses(
    image: list[list[int]] | tuple[Any, ...],
    bit_depth: int,
    scales: int | Iterable[int],
) -> dict[int, dict[str, dict[str, list[list[int]]]]]:
    """Compute exact undecimated H/V response maps directly from frozen A2.

    Args:
        image: Nonempty rectangular ``H x W`` nested list/tuple of Python
            integers (booleans rejected), each in ``[0, 2**bit_depth - 1]``.
            Numpy arrays must first be converted with ``.tolist()`` so every
            sample is exactly ``int``.
        bit_depth: Positive integer ``b >= 1`` declaring the input domain.
        scales: One positive integer scale or a nonempty iterable of
            positive integer scales. Entries are deduplicated and returned
            in ascending order.

    Returns:
        Mapping ``{j: {"H": {...}, "V": {...}}}`` for each requested scale
        ``j`` in ascending order. Each orientation mapping holds:

        - ``negative_sum``: ``H x W`` Python integers (H: left half,
          V: top half);
        - ``positive_sum``: ``H x W`` Python integers (H: right half,
          V: bottom half);
        - ``signed_response``: ``H x W`` Python integers
          (``C_H = left - right``, ``C_V = top - bottom``);
        - ``magnitude``: ``H x W`` Python integers (``abs(C)``).

        ``maps[r][c]`` is the response centred at ``(r, c)`` on the
        original lattice with no decimation. All arithmetic uses exact
        Python integers with reflected-sample multiplicity preserved.

    Raises:
        TypeError: For malformed shapes, non-integer samples/scales/bit
            depth (including booleans and floats), or invalid containers.
        ValueError: For empty images/scales, ragged rows, non-positive
            scales/bit depth, or samples outside ``[0, 2**b - 1]``.
    """
    _require_bit_depth(bit_depth)
    scale_tuple = _normalize_scales(scales)
    rows, height, width = _validate_image(image, bit_depth)
    result: dict[int, dict[str, dict[str, list[list[int]]]]] = {}
    for j in scale_tuple:
        h = 1 << (j - 1)
        offsets = list(range(-h, h))
        row_all_ref = [
            [reflect_index(r + dr, height) for dr in offsets] for r in range(height)
        ]
        col_all_ref = [
            [reflect_index(c + dc, width) for dc in offsets] for c in range(width)
        ]
        row_neg_ref = [row[:h] for row in row_all_ref]
        row_pos_ref = [row[h:] for row in row_all_ref]
        col_neg_ref = [col[:h] for col in col_all_ref]
        col_pos_ref = [col[h:] for col in col_all_ref]
        h_neg_map = [[0] * width for _ in range(height)]
        h_pos_map = [[0] * width for _ in range(height)]
        h_signed_map = [[0] * width for _ in range(height)]
        h_magnitude_map = [[0] * width for _ in range(height)]
        v_neg_map = [[0] * width for _ in range(height)]
        v_pos_map = [[0] * width for _ in range(height)]
        v_signed_map = [[0] * width for _ in range(height)]
        v_magnitude_map = [[0] * width for _ in range(height)]
        for r in range(height):
            r_all = row_all_ref[r]
            r_neg = row_neg_ref[r]
            r_pos = row_pos_ref[r]
            for c in range(width):
                c_all = col_all_ref[c]
                c_neg = col_neg_ref[c]
                c_pos = col_pos_ref[c]
                h_neg = 0
                for rr in r_all:
                    source_row = rows[rr]
                    for cc in c_neg:
                        h_neg += source_row[cc]
                h_pos = 0
                for rr in r_all:
                    source_row = rows[rr]
                    for cc in c_pos:
                        h_pos += source_row[cc]
                v_neg = 0
                for rr in r_neg:
                    source_row = rows[rr]
                    for cc in c_all:
                        v_neg += source_row[cc]
                v_pos = 0
                for rr in r_pos:
                    source_row = rows[rr]
                    for cc in c_all:
                        v_pos += source_row[cc]
                c_h = h_neg - h_pos
                c_v = v_neg - v_pos
                h_neg_map[r][c] = h_neg
                h_pos_map[r][c] = h_pos
                h_signed_map[r][c] = c_h
                h_magnitude_map[r][c] = c_h if c_h >= 0 else -c_h
                v_neg_map[r][c] = v_neg
                v_pos_map[r][c] = v_pos
                v_signed_map[r][c] = c_v
                v_magnitude_map[r][c] = c_v if c_v >= 0 else -c_v
        result[j] = {
            "H": {
                "negative_sum": h_neg_map,
                "positive_sum": h_pos_map,
                "signed_response": h_signed_map,
                "magnitude": h_magnitude_map,
            },
            "V": {
                "negative_sum": v_neg_map,
                "positive_sum": v_pos_map,
                "signed_response": v_signed_map,
                "magnitude": v_magnitude_map,
            },
        }
    return result
