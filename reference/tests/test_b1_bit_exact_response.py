"""Phase B1 bit-exact H/V response reference tests (CLASSICAL-EXACT).

Every core support/reflection/orientation expectation below is derived by
hand or by small independent brute-force helpers defined in this file. The
implementation under test is never used to compute an expected answer.
Fixture expectations come from the frozen ledger
``artifacts/a2_predicate_fixtures.json``. No A2 test helper and no A7
implementation is imported or called.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from scripts import b1_bit_exact_response as b1

ROOT = Path(__file__).resolve().parents[1]
LEDGER_PATH = ROOT / "artifacts" / "a2_predicate_fixtures.json"
SCRIPT_PATH = ROOT / "scripts" / "b1_bit_exact_response.py"
TEST_PATH = Path(__file__).resolve()

INT64_MAX = (1 << 63) - 1
INT64_MIN = -(1 << 63)


def _indep_reflect(q: int, length: int) -> int:
    """Independent edge-inclusive reflection used only for expectations."""
    if type(q) is not int or type(length) is not int:
        raise AssertionError("independent reflect needs strict ints")
    if length < 1:
        raise AssertionError("independent reflect needs positive length")
    remainder = q % (2 * length)
    if remainder < length:
        return remainder
    return 2 * length - 1 - remainder


def _indep_n_half(j: int) -> int:
    return 1 << (2 * j - 1)


def _indep_half_sums(
    image: list[list[int]], height: int, width: int, j: int, r: int, c: int
) -> tuple[int, int, int, int]:
    """Brute-force (H left, H right, V top, V bottom) with multiplicity."""
    h = 1 << (j - 1)
    h_left = 0
    h_right = 0
    v_top = 0
    v_bottom = 0
    for dr in range(-h, h):
        rr = _indep_reflect(r + dr, height)
        for dc in range(-h, 0):
            cc = _indep_reflect(c + dc, width)
            h_left += image[rr][cc]
        for dc in range(0, h):
            cc = _indep_reflect(c + dc, width)
            h_right += image[rr][cc]
    for dr in range(-h, 0):
        rr = _indep_reflect(r + dr, height)
        for dc in range(-h, h):
            cc = _indep_reflect(c + dc, width)
            v_top += image[rr][cc]
    for dr in range(0, h):
        rr = _indep_reflect(r + dr, height)
        for dc in range(-h, h):
            cc = _indep_reflect(c + dc, width)
            v_bottom += image[rr][cc]
    return h_left, h_right, v_top, v_bottom


def _indep_response_at(
    image: list[list[int]], height: int, width: int, j: int,
    orientation: str, r: int, c: int,
) -> tuple[int, int, int, int]:
    """Return (negative, positive, signed, magnitude) at any integer centre."""
    h_left, h_right, v_top, v_bottom = _indep_half_sums(
        image, height, width, j, r, c
    )
    if orientation == "H":
        signed = h_left - h_right
        return h_left, h_right, signed, abs(signed)
    if orientation == "V":
        signed = v_top - v_bottom
        return v_top, v_bottom, signed, abs(signed)
    raise AssertionError("orientation must be H or V")


def _assert_complete_trace_evidence(
    testcase: unittest.TestCase,
    trace: dict,
    image: list[list[int]],
    height: int,
    width: int,
    j: int,
    context: str,
) -> None:
    """Independently validate stored raw/reflected/value half evidence.

    Every applicable ``negative_raw``/``positive_raw`` list is mapped
    through the frozen edge-inclusive reflection formula, resolved
    against the fixture image with multiplicity and exact list
    length/order preserved, and each stored half sum is recomputed
    from its stored values. Stored signed/magnitude fields are checked
    for internal ``negative - positive`` consistency wherever present.
    Only the independent helpers in this file are used.
    """
    for side in ("negative", "positive"):
        raw_field = f"{side}_raw"
        ref_field = f"{side}_reflected"
        val_field = f"{side}_values"
        sum_field = f"{side}_sum"
        if raw_field not in trace or ref_field not in trace:
            continue
        if val_field not in trace:
            continue
        raw = trace[raw_field]
        stored_ref = trace[ref_field]
        stored_vals = trace[val_field]
        expected_ref = [
            [_indep_reflect(rr, height), _indep_reflect(cc, width)]
            for rr, cc in raw
        ]
        testcase.assertEqual(
            stored_ref, expected_ref, msg=f"{context} {side} reflected"
        )
        testcase.assertEqual(
            stored_vals,
            [image[rr][cc] for rr, cc in expected_ref],
            msg=f"{context} {side} values",
        )
        testcase.assertEqual(
            len(stored_ref), len(raw), msg=f"{context} {side} reflected length"
        )
        testcase.assertEqual(
            len(stored_vals), len(raw), msg=f"{context} {side} values length"
        )
        testcase.assertEqual(
            len(raw), _indep_n_half(j), msg=f"{context} {side} multiplicity"
        )
        if sum_field in trace:
            testcase.assertEqual(
                trace[sum_field], sum(stored_vals), msg=f"{context} {side} sum"
            )
    if "negative_sum" in trace and "positive_sum" in trace:
        if "signed_response" in trace:
            testcase.assertEqual(
                trace["signed_response"],
                trace["negative_sum"] - trace["positive_sum"],
                msg=f"{context} signed",
            )
    if "signed_response" in trace and "magnitude" in trace:
        testcase.assertEqual(
            trace["magnitude"],
            abs(trace["signed_response"]),
            msg=f"{context} magnitude",
        )


def _transpose(image: list[list[int]]) -> list[list[int]]:
    return [list(row) for row in zip(*image)]


def _load_ledger() -> dict:
    return json.loads(LEDGER_PATH.read_bytes().decode("utf-8"))


def _fixture_by_id(records: list[dict], fixture_id: str) -> dict:
    matches = [record for record in records if record.get("fixture_id") == fixture_id]
    if len(matches) != 1:
        raise AssertionError(f"expected one fixture {fixture_id}")
    return matches[0]


class B1ConstantResponseTests(unittest.TestCase):
    def test_constant_image_gives_zero_signed_and_magnitude(self) -> None:
        image = [[7] * 4 for _ in range(3)]
        result = b1.bit_exact_responses(image, 4, (1, 2, 3))
        self.assertEqual(sorted(result), [1, 2, 3])
        for j in (1, 2, 3):
            expected_half = 7 * _indep_n_half(j)
            for orientation in ("H", "V"):
                node = result[j][orientation]
                for r in range(3):
                    for c in range(4):
                        self.assertEqual(node["negative_sum"][r][c], expected_half)
                        self.assertEqual(node["positive_sum"][r][c], expected_half)
                        self.assertEqual(node["signed_response"][r][c], 0)
                        self.assertEqual(node["magnitude"][r][c], 0)

    def test_constant_singleton_axes_still_give_zero_response(self) -> None:
        cases = [
            ([[3]], 2, (1, 2)),
            ([[5, 5, 5, 5, 5]], 3, (1, 2)),
            ([[6], [6], [6], [6], [6]], 3, (1, 2)),
            ([[1]], 1, (1, 2, 3)),
        ]
        for image, bit_depth, scales in cases:
            with self.subTest(image=image, bit_depth=bit_depth, scales=scales):
                height, width = len(image), len(image[0])
                value = image[0][0]
                result = b1.bit_exact_responses(image, bit_depth, scales)
                for j in scales:
                    expected_half = value * _indep_n_half(j)
                    for orientation in ("H", "V"):
                        node = result[j][orientation]
                        self.assertEqual(len(node["negative_sum"]), height)
                        self.assertEqual(len(node["negative_sum"][0]), width)
                        for r in range(height):
                            for c in range(width):
                                self.assertEqual(
                                    node["negative_sum"][r][c], expected_half
                                )
                                self.assertEqual(
                                    node["positive_sum"][r][c], expected_half
                                )
                                self.assertEqual(node["signed_response"][r][c], 0)
                                self.assertEqual(node["magnitude"][r][c], 0)


class B1StepEdgeTests(unittest.TestCase):
    def test_vertical_step_selects_h_channel_with_expected_sign(self) -> None:
        image = [[0, 0, 5, 5] for _ in range(4)]
        result = b1.bit_exact_responses(image, 3, (1,))[1]
        # Hand derivation at (1,2), j=1, h=1: rows {0,1} interior, left
        # column 1 -> 0+0=0, right column 2 -> 5+5=10.
        self.assertEqual(result["H"]["negative_sum"][1][2], 0)
        self.assertEqual(result["H"]["positive_sum"][1][2], 10)
        self.assertEqual(result["H"]["signed_response"][1][2], -10)
        self.assertEqual(result["H"]["magnitude"][1][2], 10)
        # V channel sees identical rows, so top and bottom halves match.
        self.assertEqual(result["V"]["negative_sum"][1][2], 5)
        self.assertEqual(result["V"]["positive_sum"][1][2], 5)
        self.assertEqual(result["V"]["signed_response"][1][2], 0)
        self.assertEqual(result["V"]["magnitude"][1][2], 0)
        # Away from the edge the H response vanishes.
        self.assertEqual(result["H"]["signed_response"][1][1], 0)
        self.assertEqual(result["H"]["magnitude"][1][1], 0)

    def test_horizontal_step_selects_v_channel_with_expected_sign(self) -> None:
        image = [
            [0, 0, 0, 0],
            [0, 0, 0, 0],
            [5, 5, 5, 5],
            [5, 5, 5, 5],
        ]
        result = b1.bit_exact_responses(image, 3, (1,))[1]
        # Transpose of the vertical hand case at (2,1).
        self.assertEqual(result["V"]["negative_sum"][2][1], 0)
        self.assertEqual(result["V"]["positive_sum"][2][1], 10)
        self.assertEqual(result["V"]["signed_response"][2][1], -10)
        self.assertEqual(result["V"]["magnitude"][2][1], 10)
        self.assertEqual(result["H"]["signed_response"][2][1], 0)
        self.assertEqual(result["H"]["magnitude"][2][1], 0)

    def test_h_v_step_pair_is_transpose_symmetric(self) -> None:
        vertical = [[0, 0, 5, 5] for _ in range(4)]
        horizontal = _transpose(vertical)
        self.assertEqual(
            horizontal,
            [
                [0, 0, 0, 0],
                [0, 0, 0, 0],
                [5, 5, 5, 5],
                [5, 5, 5, 5],
            ],
        )
        scales = (1, 2)
        vertical_maps = b1.bit_exact_responses(vertical, 3, scales)
        horizontal_maps = b1.bit_exact_responses(horizontal, 3, scales)
        for j in scales:
            for r in range(4):
                for c in range(4):
                    with self.subTest(j=j, r=r, c=c):
                        self.assertEqual(
                            vertical_maps[j]["H"]["negative_sum"][r][c],
                            horizontal_maps[j]["V"]["negative_sum"][c][r],
                        )
                        self.assertEqual(
                            vertical_maps[j]["H"]["positive_sum"][r][c],
                            horizontal_maps[j]["V"]["positive_sum"][c][r],
                        )
                        self.assertEqual(
                            vertical_maps[j]["H"]["signed_response"][r][c],
                            horizontal_maps[j]["V"]["signed_response"][c][r],
                        )
                        self.assertEqual(
                            vertical_maps[j]["H"]["magnitude"][r][c],
                            horizontal_maps[j]["V"]["magnitude"][c][r],
                        )
                        self.assertEqual(
                            vertical_maps[j]["V"]["negative_sum"][r][c],
                            horizontal_maps[j]["H"]["negative_sum"][c][r],
                        )
                        self.assertEqual(
                            vertical_maps[j]["V"]["signed_response"][r][c],
                            horizontal_maps[j]["H"]["signed_response"][c][r],
                        )

    def test_generic_transpose_swaps_h_and_v(self) -> None:
        image = [[(r * 5 + c) % 8 for c in range(5)] for r in range(4)]
        transposed = _transpose(image)
        scales = (1, 2)
        maps = b1.bit_exact_responses(image, 4, scales)
        transposed_maps = b1.bit_exact_responses(transposed, 4, scales)
        for j in scales:
            for r in range(4):
                for c in range(5):
                    with self.subTest(j=j, r=r, c=c):
                        self.assertEqual(
                            maps[j]["H"]["signed_response"][r][c],
                            transposed_maps[j]["V"]["signed_response"][c][r],
                        )
                        self.assertEqual(
                            maps[j]["V"]["signed_response"][r][c],
                            transposed_maps[j]["H"]["signed_response"][c][r],
                        )
                        self.assertEqual(
                            maps[j]["H"]["negative_sum"][r][c],
                            transposed_maps[j]["V"]["negative_sum"][c][r],
                        )
                        self.assertEqual(
                            maps[j]["V"]["positive_sum"][r][c],
                            transposed_maps[j]["H"]["positive_sum"][c][r],
                        )


class B1OffsetInvarianceTests(unittest.TestCase):
    def test_intensity_offset_shifts_halves_and_preserves_signed(self) -> None:
        base = [
            [1, 2, 3, 4, 5],
            [5, 4, 3, 2, 1],
            [0, 1, 2, 3, 4],
            [4, 3, 2, 1, 0],
        ]
        offset = 3
        shifted = [[value + offset for value in row] for row in base]
        scales = (1, 2, 3)
        base_maps = b1.bit_exact_responses(base, 4, scales)
        shifted_maps = b1.bit_exact_responses(shifted, 4, scales)
        for j in scales:
            shift = offset * _indep_n_half(j)
            for orientation in ("H", "V"):
                for field in (
                    "negative_sum",
                    "positive_sum",
                    "signed_response",
                    "magnitude",
                ):
                    for r in range(4):
                        for c in range(5):
                            with self.subTest(
                                j=j, orientation=orientation, field=field, r=r, c=c
                            ):
                                actual = shifted_maps[j][orientation][field][r][c]
                                expected_base = base_maps[j][orientation][field][r][c]
                                if field in ("negative_sum", "positive_sum"):
                                    self.assertEqual(actual, expected_base + shift)
                                else:
                                    self.assertEqual(actual, expected_base)


class B1ScalingTests(unittest.TestCase):
    def test_scaling_before_clipping_multiplies_all_fields(self) -> None:
        base = [
            [1, 2, 3],
            [3, 2, 1],
            [0, 2, 4],
        ]
        factor = 2
        scaled = [[value * factor for value in row] for row in base]
        scales = (1, 2)
        base_maps = b1.bit_exact_responses(base, 4, scales)
        scaled_maps = b1.bit_exact_responses(scaled, 4, scales)
        for j in scales:
            for orientation in ("H", "V"):
                for field in (
                    "negative_sum",
                    "positive_sum",
                    "signed_response",
                    "magnitude",
                ):
                    for r in range(3):
                        for c in range(3):
                            with self.subTest(
                                j=j, orientation=orientation, field=field, r=r, c=c
                            ):
                                self.assertEqual(
                                    scaled_maps[j][orientation][field][r][c],
                                    factor * base_maps[j][orientation][field][r][c],
                                )

    def test_out_of_range_scaled_input_is_rejected_never_clipped(self) -> None:
        with self.assertRaises(ValueError):
            b1.bit_exact_responses([[10, 12], [14, 20]], 4, (1,))
        with self.assertRaises(ValueError):
            b1.bit_exact_responses([[0, 30]], 4, (1,))
        # The scaled image that would clip under sloppy handling must raise.
        base = [[6, 7], [5, 4]]
        factor = 3
        scaled = [[value * factor for value in row] for row in base]
        self.assertIn(21, scaled[0])
        with self.assertRaises(ValueError):
            b1.bit_exact_responses(scaled, 4, (1,))


class B1ReflectionTests(unittest.TestCase):
    def test_reflection_formula_matches_hand_tables(self) -> None:
        self.assertEqual(
            [b1.reflect_index(q, 8) for q in (-2, -1, 0, 1)], [1, 0, 0, 1]
        )
        self.assertEqual(
            [b1.reflect_index(q, 8) for q in (6, 7, 8, 9)], [6, 7, 7, 6]
        )
        self.assertEqual(
            [b1.reflect_index(q, 4) for q in range(-6, 10)],
            [2, 3, 3, 2, 1, 0, 0, 1, 2, 3, 3, 2, 1, 0, 0, 1],
        )
        self.assertEqual([b1.reflect_index(q, 1) for q in range(-4, 5)], [0] * 9)
        # Hand-computed distant coordinates for L=3 (period 6).
        self.assertEqual(b1.reflect_index(7, 3), 1)
        self.assertEqual(b1.reflect_index(-7, 3), 0)
        self.assertEqual(b1.reflect_index(100, 3), 1)
        self.assertEqual(b1.reflect_index(-100, 3), 2)
        self.assertEqual(b1.reflect_index(1000, 5), 0)
        self.assertEqual(b1.reflect_index(-1000, 5), 0)
        with self.assertRaises(ValueError):
            b1.reflect_index(0, 0)
        with self.assertRaises(TypeError):
            b1.reflect_index(1.0, 4)
        with self.assertRaises(TypeError):
            b1.reflect_index(True, 4)

    def test_coordinate_coded_fixture_reflection_and_responses(self) -> None:
        ledger = _load_ledger()
        fixture = _fixture_by_id(
            ledger["fixtures"]["eight_by_eight"], "F8_REFLECT_COORDINATE_CODED"
        )
        for check in fixture["reflection_checks"]:
            length = check["axis_length"]
            for raw, expected in zip(check["raw"], check["reflected"]):
                with self.subTest(length=length, raw=raw):
                    self.assertEqual(b1.reflect_index(raw, length), expected)
        image = fixture["image"]
        result = b1.bit_exact_responses(image, fixture["b"], (fixture["j"],))[fixture["j"]]
        for check in fixture["response_checks"]:
            r, c = check["coordinate"]
            for orientation in ("H", "V"):
                with self.subTest(coordinate=(r, c), orientation=orientation):
                    stored = check[orientation]
                    self.assertEqual(
                        result[orientation]["negative_sum"][r][c],
                        stored["negative_sum"],
                    )
                    self.assertEqual(
                        result[orientation]["positive_sum"][r][c],
                        stored["positive_sum"],
                    )
                    self.assertEqual(
                        result[orientation]["signed_response"][r][c],
                        stored["signed_response"],
                    )
                    self.assertEqual(
                        result[orientation]["magnitude"][r][c], stored["magnitude"]
                    )
                    self.assertEqual(
                        result[orientation]["negative_sum"][r][c],
                        stored["negative"]["sum"],
                    )
                    self.assertEqual(
                        result[orientation]["positive_sum"][r][c],
                        stored["positive"]["sum"],
                    )

    def test_support_wider_than_axis_matches_independent_brute_force(self) -> None:
        image = [
            [1, 2, 3],
            [4, 5, 6],
        ]
        height, width = 2, 3
        result = b1.bit_exact_responses(image, 4, (4,))[4]
        for orientation in ("H", "V"):
            for r in range(height):
                for c in range(width):
                    with self.subTest(orientation=orientation, r=r, c=c):
                        expected = _indep_response_at(
                            image, height, width, 4, orientation, r, c
                        )
                        self.assertEqual(
                            result[orientation]["negative_sum"][r][c], expected[0]
                        )
                        self.assertEqual(
                            result[orientation]["positive_sum"][r][c], expected[1]
                        )
                        self.assertEqual(
                            result[orientation]["signed_response"][r][c], expected[2]
                        )
                        self.assertEqual(
                            result[orientation]["magnitude"][r][c], expected[3]
                        )
        # Singleton axis with an even wider support exercises L=1 multiplicity.
        thin = [[2, 7]]
        thin_result = b1.bit_exact_responses(thin, 4, (3,))[3]
        for orientation in ("H", "V"):
            for c in range(2):
                with self.subTest(orientation=orientation, c=c):
                    expected = _indep_response_at(thin, 1, 2, 3, orientation, 0, c)
                    self.assertEqual(
                        thin_result[orientation]["negative_sum"][0][c], expected[0]
                    )
                    self.assertEqual(
                        thin_result[orientation]["positive_sum"][0][c], expected[1]
                    )
                    self.assertEqual(
                        thin_result[orientation]["signed_response"][0][c], expected[2]
                    )


class B1OverflowProtectionTests(unittest.TestCase):
    def test_exact_arithmetic_beyond_signed_64_bit_range(self) -> None:
        bit_depth = 70
        maximum = (1 << bit_depth) - 1
        self.assertGreater(maximum, INT64_MAX)
        constant = [[maximum, maximum], [maximum, maximum]]
        constant_maps = b1.bit_exact_responses(constant, bit_depth, (1,))[1]
        expected_half = 2 * maximum
        self.assertGreater(expected_half, INT64_MAX)
        for orientation in ("H", "V"):
            for r in range(2):
                for c in range(2):
                    with self.subTest(orientation=orientation, r=r, c=c):
                        self.assertEqual(
                            constant_maps[orientation]["negative_sum"][r][c],
                            expected_half,
                        )
                        self.assertEqual(
                            constant_maps[orientation]["positive_sum"][r][c],
                            expected_half,
                        )
                        self.assertEqual(
                            constant_maps[orientation]["signed_response"][r][c], 0
                        )
                        self.assertEqual(
                            constant_maps[orientation]["magnitude"][r][c], 0
                        )
                        self.assertIsInstance(
                            constant_maps[orientation]["negative_sum"][r][c], int
                        )
        step = [[0, maximum], [0, maximum]]
        step_maps = b1.bit_exact_responses(step, bit_depth, (1,))[1]
        # Hand derivation at (0,1), j=1: rows {-1,0} reflect to {0,0} on a
        # height-2 axis, so H left is 0+0 and H right is MAX+MAX.
        self.assertEqual(step_maps["H"]["negative_sum"][0][1], 0)
        self.assertEqual(step_maps["H"]["positive_sum"][0][1], 2 * maximum)
        self.assertEqual(step_maps["H"]["signed_response"][0][1], -2 * maximum)
        self.assertEqual(step_maps["H"]["magnitude"][0][1], 2 * maximum)
        self.assertGreater(step_maps["H"]["magnitude"][0][1], INT64_MAX)
        self.assertLess(step_maps["H"]["signed_response"][0][1], INT64_MIN)
        # Independent Python-integer cross-check (not via the module widths).
        self.assertEqual(2 * maximum, maximum + maximum)
        self.assertEqual(abs(-2 * maximum), 2 * maximum)


class B1TranslationEquivarianceTests(unittest.TestCase):
    def test_interior_translation_preserves_all_response_fields(self) -> None:
        height = width = 12
        bit_depth = 4
        peak = 9

        def _rectangle(rows: range, columns: range) -> list[list[int]]:
            grid = [[0] * width for _ in range(height)]
            for r in rows:
                for c in columns:
                    grid[r][c] = peak
            return grid

        base = _rectangle(range(4, 8), range(4, 7))
        moved = _rectangle(range(6, 10), range(5, 8))
        drift = (2, 1)
        scales = (1, 2)
        largest_h = 1 << (max(scales) - 1)
        base_maps = b1.bit_exact_responses(base, bit_depth, scales)
        moved_maps = b1.bit_exact_responses(moved, bit_depth, scales)
        pairs = [(5, 5), (5, 6), (6, 5), (7, 5)]
        for r, c in pairs:
            target = (r + drift[0], c + drift[1])
            # Largest requested supports must not reflect at either endpoint.
            for centre, label in (((r, c), "base"), (target, "moved")):
                for dr in range(-largest_h, largest_h):
                    for dc in range(-largest_h, largest_h):
                        with self.subTest(centre=centre, dr=dr, dc=dc):
                            self.assertGreaterEqual(centre[0] + dr, 0)
                            self.assertLess(centre[0] + dr, height)
                            self.assertGreaterEqual(centre[1] + dc, 0)
                            self.assertLess(centre[1] + dc, width)
            _ = label
            for j in scales:
                for orientation in ("H", "V"):
                    for field in (
                        "negative_sum",
                        "positive_sum",
                        "signed_response",
                        "magnitude",
                    ):
                        with self.subTest(
                            pair=((r, c), target),
                            j=j,
                            orientation=orientation,
                            field=field,
                        ):
                            self.assertEqual(
                                moved_maps[j][orientation][field][target[0]][target[1]],
                                base_maps[j][orientation][field][r][c],
                            )


class B1DiagonalResponseTests(unittest.TestCase):
    def test_diagonal_line_uses_h_and_v_without_diagonal_channel(self) -> None:
        image = [[12 if r == c else 0 for c in range(5)] for r in range(5)]
        scales = (1, 2)
        result = b1.bit_exact_responses(image, 4, scales)
        for j in scales:
            self.assertEqual(set(result[j]), {"H", "V"})
            for orientation in ("H", "V"):
                self.assertEqual(
                    set(result[j][orientation]),
                    {
                        "negative_sum",
                        "positive_sum",
                        "signed_response",
                        "magnitude",
                    },
                )
        # The symmetric diagonal image must satisfy H(r,c) == V(c,r).
        for j in scales:
            for r in range(5):
                for c in range(5):
                    with self.subTest(j=j, r=r, c=c):
                        self.assertEqual(
                            result[j]["H"]["signed_response"][r][c],
                            result[j]["V"]["signed_response"][c][r],
                        )
                        self.assertEqual(
                            result[j]["H"]["magnitude"][r][c],
                            result[j]["V"]["magnitude"][c][r],
                        )
        # Both channels fire somewhere: no silent diagonal-only path exists.
        h_peak = max(
            result[1]["H"]["magnitude"][r][c] for r in range(5) for c in range(5)
        )
        v_peak = max(
            result[1]["V"]["magnitude"][r][c] for r in range(5) for c in range(5)
        )
        self.assertGreater(h_peak, 0)
        self.assertGreater(v_peak, 0)
        self.assertEqual(h_peak, v_peak)

    def test_diagonal_step_transpose_relationship(self) -> None:
        upper = [[10 if c > r else 0 for c in range(4)] for r in range(4)]
        lower = _transpose(upper)
        scales = (1, 2)
        upper_maps = b1.bit_exact_responses(upper, 4, scales)
        lower_maps = b1.bit_exact_responses(lower, 4, scales)
        for j in scales:
            for r in range(4):
                for c in range(4):
                    with self.subTest(j=j, r=r, c=c):
                        self.assertEqual(
                            upper_maps[j]["H"]["signed_response"][r][c],
                            lower_maps[j]["V"]["signed_response"][c][r],
                        )
                        self.assertEqual(
                            upper_maps[j]["V"]["signed_response"][r][c],
                            lower_maps[j]["H"]["signed_response"][c][r],
                        )
        peak_h = max(
            upper_maps[1]["H"]["magnitude"][r][c]
            for r in range(4)
            for c in range(4)
        )
        peak_v = max(
            upper_maps[1]["V"]["magnitude"][r][c]
            for r in range(4)
            for c in range(4)
        )
        self.assertGreater(peak_h, 0)
        self.assertGreater(peak_v, 0)


class B1FrozenFixtureAgreementTests(unittest.TestCase):
    def test_all_predicate_fixture_responses_agree_exactly(self) -> None:
        ledger = _load_ledger()
        eight = ledger["fixtures"]["eight_by_eight"]
        for fixture in eight:
            if fixture["fixture_id"] == "F8_REFLECT_COORDINATE_CODED":
                continue
            with self.subTest(fixture=fixture["fixture_id"]):
                image = fixture["image"]
                height, width = fixture["H"], fixture["W"]
                bit_depth = fixture["b"]
                scale_keys = sorted(
                    {
                        key
                        for point in fixture["points"]
                        for key in point["scales"]
                    },
                    key=int,
                )
                scales = tuple(int(key) for key in scale_keys)
                maps = b1.bit_exact_responses(image, bit_depth, scales)
                for point in fixture["points"]:
                    r, c = point["coordinate"]
                    for scale_key, orientations in point["scales"].items():
                        j = int(scale_key)
                        for orientation in ("H", "V"):
                            stored = orientations[orientation]
                            with self.subTest(
                                coordinate=(r, c), j=j, orientation=orientation
                            ):
                                self.assertEqual(
                                    maps[j][orientation]["negative_sum"][r][c],
                                    stored["negative_sum"],
                                )
                                self.assertEqual(
                                    maps[j][orientation]["positive_sum"][r][c],
                                    stored["positive_sum"],
                                )
                                self.assertEqual(
                                    maps[j][orientation]["signed_response"][r][c],
                                    stored["signed_response"],
                                )
                                self.assertEqual(
                                    maps[j][orientation]["magnitude"][r][c],
                                    stored["magnitude"],
                                )
                                # Complete M-004 evidence: reflected traces and
                                # sampled values recomputed independently.
                                for raw_field, ref_field, val_field in (
                                    (
                                        "negative_raw",
                                        "negative_reflected",
                                        "negative_values",
                                    ),
                                    (
                                        "positive_raw",
                                        "positive_reflected",
                                        "positive_values",
                                    ),
                                ):
                                    raw = stored[raw_field]
                                    expected_ref = [
                                        [
                                            _indep_reflect(rr, height),
                                            _indep_reflect(cc, width),
                                        ]
                                        for rr, cc in raw
                                    ]
                                    self.assertEqual(stored[ref_field], expected_ref)
                                    self.assertEqual(
                                        stored[val_field],
                                        [
                                            image[rr][cc]
                                            for rr, cc in expected_ref
                                        ],
                                    )
                                    self.assertEqual(len(stored[ref_field]), len(raw))
                                    self.assertEqual(len(stored[val_field]), len(raw))
                                key = (
                                    "negative_sum"
                                    if raw_field == "negative_raw"
                                    else "positive_sum"
                                )
                                _ = key
                                self.assertEqual(
                                    stored["negative_sum"], sum(stored["negative_values"])
                                )
                                self.assertEqual(
                                    stored["positive_sum"], sum(stored["positive_values"])
                                )
                                # Neighbour magnitudes live on the same full
                                # maps whenever the neighbour stays on Omega;
                                # otherwise recompute with the independent
                                # arbitrary-centre helper.
                                dr, dc = (0, 1) if orientation == "H" else (1, 0)
                                for side, sign in (("negative", -1), ("positive", 1)):
                                    neighbour = (r + sign * dr, c + sign * dc)
                                    stored_key = (
                                        "negative_neighbour_magnitude"
                                        if side == "negative"
                                        else "positive_neighbour_magnitude"
                                    )
                                    if 0 <= neighbour[0] < height and 0 <= neighbour[1] < width:
                                        self.assertEqual(
                                            maps[j][orientation]["magnitude"][
                                                neighbour[0]
                                            ][neighbour[1]],
                                            stored[stored_key],
                                        )
                                        neighbour_trace = stored[side]
                                        self.assertEqual(
                                            maps[j][orientation]["negative_sum"][
                                                neighbour[0]
                                            ][neighbour[1]],
                                            neighbour_trace["negative_sum"],
                                        )
                                        self.assertEqual(
                                            maps[j][orientation]["positive_sum"][
                                                neighbour[0]
                                            ][neighbour[1]],
                                            neighbour_trace["positive_sum"],
                                        )
                                        self.assertEqual(
                                            maps[j][orientation]["signed_response"][
                                                neighbour[0]
                                            ][neighbour[1]],
                                            neighbour_trace["signed_response"],
                                        )
                                    else:
                                        _, _, _, expected_mag = _indep_response_at(
                                            image,
                                            height,
                                            width,
                                            j,
                                            orientation,
                                            neighbour[0],
                                            neighbour[1],
                                        )
                                        self.assertEqual(expected_mag, stored[stored_key])

    def test_all_sixteen_by_sixteen_points_and_boundaries_agree(self) -> None:
        ledger = _load_ledger()
        sixteen = ledger["fixtures"]["sixteen_by_sixteen"]
        for fixture in sixteen:
            with self.subTest(fixture=fixture["fixture_id"]):
                image = fixture["image"]
                height, width = fixture["H"], fixture["W"]
                bit_depth = fixture["b"]
                scale_keys = sorted(
                    {
                        key
                        for point in fixture["points"]
                        for key in point["scales"]
                    },
                    key=int,
                )
                scales = tuple(int(key) for key in scale_keys)
                maps = b1.bit_exact_responses(image, bit_depth, scales)
                for point in fixture["points"]:
                    r, c = point["coordinate"]
                    for scale_key, orientations in point["scales"].items():
                        j = int(scale_key)
                        for orientation in ("H", "V"):
                            stored = orientations[orientation]
                            with self.subTest(
                                coordinate=(r, c), j=j, orientation=orientation
                            ):
                                self.assertEqual(
                                    maps[j][orientation]["negative_sum"][r][c],
                                    stored["negative_sum"],
                                )
                                self.assertEqual(
                                    maps[j][orientation]["positive_sum"][r][c],
                                    stored["positive_sum"],
                                )
                                self.assertEqual(
                                    maps[j][orientation]["signed_response"][r][c],
                                    stored["signed_response"],
                                )
                                self.assertEqual(
                                    maps[j][orientation]["magnitude"][r][c],
                                    stored["magnitude"],
                                )
                                self.assertEqual(
                                    stored["negative_sum"], sum(stored["negative_values"])
                                )
                                self.assertEqual(
                                    stored["positive_sum"], sum(stored["positive_values"])
                                )
                                # Complete M-004 evidence: every stored raw
                                # coordinate, reflected coordinate, and
                                # queried value list recomputed
                                # independently with multiplicity preserved.
                                context = (
                                    f"{fixture['fixture_id']} {(r, c)} "
                                    f"j={j} {orientation} central"
                                )
                                _assert_complete_trace_evidence(
                                    self, stored, image, height, width, j, context
                                )
                                for side in ("negative", "positive"):
                                    sub_trace = stored.get(side)
                                    if isinstance(sub_trace, dict):
                                        _assert_complete_trace_evidence(
                                            self,
                                            sub_trace,
                                            image,
                                            height,
                                            width,
                                            j,
                                            f"{context} neighbour {side}",
                                        )
                                dr, dc = (0, 1) if orientation == "H" else (1, 0)
                                for side, sign in (("negative", -1), ("positive", 1)):
                                    neighbour = (r + sign * dr, c + sign * dc)
                                    stored_key = (
                                        "negative_neighbour_magnitude"
                                        if side == "negative"
                                        else "positive_neighbour_magnitude"
                                    )
                                    if 0 <= neighbour[0] < height and 0 <= neighbour[1] < width:
                                        self.assertEqual(
                                            maps[j][orientation]["magnitude"][
                                                neighbour[0]
                                            ][neighbour[1]],
                                            stored[stored_key],
                                        )
                                        neighbour_trace = stored[side]
                                        self.assertEqual(
                                            maps[j][orientation]["negative_sum"][
                                                neighbour[0]
                                            ][neighbour[1]],
                                            neighbour_trace["negative_sum"],
                                        )
                                        self.assertEqual(
                                            maps[j][orientation]["positive_sum"][
                                                neighbour[0]
                                            ][neighbour[1]],
                                            neighbour_trace["positive_sum"],
                                        )
                                        self.assertEqual(
                                            maps[j][orientation]["signed_response"][
                                                neighbour[0]
                                            ][neighbour[1]],
                                            neighbour_trace["signed_response"],
                                        )
                                    else:
                                        _, _, _, expected_mag = _indep_response_at(
                                            image,
                                            height,
                                            width,
                                            j,
                                            orientation,
                                            neighbour[0],
                                            neighbour[1],
                                        )
                                        self.assertEqual(expected_mag, stored[stored_key])
                for check in fixture.get("boundary_checks", []):
                    r, c = check["coordinate"]
                    j = check["j"]
                    orientation = check["orientation"]
                    with self.subTest(
                        boundary=(r, c), j=j, orientation=orientation
                    ):
                        trace = check["trace"]
                        centre = trace["center"]
                        if j not in maps:
                            extra = b1.bit_exact_responses(image, bit_depth, (j,))[j]
                        else:
                            extra = maps[j]
                        self.assertEqual(
                            extra[orientation]["negative_sum"][r][c],
                            centre["negative_sum"],
                        )
                        self.assertEqual(
                            extra[orientation]["positive_sum"][r][c],
                            centre["positive_sum"],
                        )
                        self.assertEqual(
                            extra[orientation]["signed_response"][r][c],
                            centre["signed_response"],
                        )
                        self.assertEqual(
                            extra[orientation]["magnitude"][r][c], centre["magnitude"]
                        )
                        boundary_context = (
                            f"{fixture['fixture_id']} boundary {(r, c)} "
                            f"j={j} {orientation}"
                        )
                        _assert_complete_trace_evidence(
                            self, centre, image, height, width, j,
                            f"{boundary_context} center",
                        )
                        for side in ("negative", "positive"):
                            sub_trace = trace.get(side)
                            if isinstance(sub_trace, dict):
                                _assert_complete_trace_evidence(
                                    self,
                                    sub_trace,
                                    image,
                                    height,
                                    width,
                                    j,
                                    f"{boundary_context} neighbour {side}",
                                )
                        dr, dc = (0, 1) if orientation == "H" else (1, 0)
                        for side, sign in (("negative", -1), ("positive", 1)):
                            neighbour = (r + sign * dr, c + sign * dc)
                            stored_key = (
                                "negative_neighbour_magnitude"
                                if side == "negative"
                                else "positive_neighbour_magnitude"
                            )
                            if 0 <= neighbour[0] < height and 0 <= neighbour[1] < width:
                                self.assertEqual(
                                    extra[orientation]["magnitude"][neighbour[0]][
                                        neighbour[1]
                                    ],
                                    trace[stored_key],
                                )
                                neighbour_trace = trace[side]
                                self.assertEqual(
                                    extra[orientation]["negative_sum"][
                                        neighbour[0]
                                    ][neighbour[1]],
                                    neighbour_trace["negative_sum"],
                                )
                                self.assertEqual(
                                    extra[orientation]["positive_sum"][
                                        neighbour[0]
                                    ][neighbour[1]],
                                    neighbour_trace["positive_sum"],
                                )
                                self.assertEqual(
                                    extra[orientation]["signed_response"][
                                        neighbour[0]
                                    ][neighbour[1]],
                                    neighbour_trace["signed_response"],
                                )
                            else:
                                _, _, _, expected_mag = _indep_response_at(
                                    image, height, width, j, orientation,
                                    neighbour[0], neighbour[1],
                                )
                                self.assertEqual(expected_mag, trace[stored_key])
                for record in fixture.get("representative_derivations", []):
                    r, c = record["coordinate"]
                    for scale_key, orientations in record["scales"].items():
                        j = int(scale_key)
                        for orientation in ("H", "V"):
                            stored = orientations[orientation]
                            with self.subTest(
                                representative=(r, c), j=j, orientation=orientation
                            ):
                                centre = (
                                    stored["center"] if "center" in stored else stored
                                )
                                self.assertEqual(
                                    maps[j][orientation]["negative_sum"][r][c],
                                    centre["negative_sum"],
                                )
                                self.assertEqual(
                                    maps[j][orientation]["positive_sum"][r][c],
                                    centre["positive_sum"],
                                )
                                self.assertEqual(
                                    maps[j][orientation]["signed_response"][r][c],
                                    centre["signed_response"],
                                )
                                self.assertEqual(
                                    maps[j][orientation]["magnitude"][r][c],
                                    centre["magnitude"],
                                )
                                rep_context = (
                                    f"{fixture['fixture_id']} representative "
                                    f"{(r, c)} j={j} {orientation}"
                                )
                                _assert_complete_trace_evidence(
                                    self, centre, image, height, width, j,
                                    f"{rep_context} center",
                                )
                                for side in ("negative", "positive"):
                                    sub_trace = stored.get(side)
                                    if isinstance(sub_trace, dict):
                                        _assert_complete_trace_evidence(
                                            self,
                                            sub_trace,
                                            image,
                                            height,
                                            width,
                                            j,
                                            f"{rep_context} neighbour {side}",
                                        )
                                    centre_sub = (
                                        centre.get(side)
                                        if centre is not stored
                                        and isinstance(centre, dict)
                                        else None
                                    )
                                    if isinstance(centre_sub, dict):
                                        _assert_complete_trace_evidence(
                                            self,
                                            centre_sub,
                                            image,
                                            height,
                                            width,
                                            j,
                                            f"{rep_context} center neighbour {side}",
                                        )
                                dr, dc = (0, 1) if orientation == "H" else (1, 0)
                                for side, sign in (("negative", -1), ("positive", 1)):
                                    neighbour = (r + sign * dr, c + sign * dc)
                                    stored_key = (
                                        "negative_neighbour_magnitude"
                                        if side == "negative"
                                        else "positive_neighbour_magnitude"
                                    )
                                    if 0 <= neighbour[0] < height and 0 <= neighbour[1] < width:
                                        self.assertEqual(
                                            maps[j][orientation]["magnitude"][
                                                neighbour[0]
                                            ][neighbour[1]],
                                            stored[stored_key],
                                        )
                                        neighbour_trace = stored[side]
                                        self.assertEqual(
                                            maps[j][orientation]["negative_sum"][
                                                neighbour[0]
                                            ][neighbour[1]],
                                            neighbour_trace["negative_sum"],
                                        )
                                        self.assertEqual(
                                            maps[j][orientation]["positive_sum"][
                                                neighbour[0]
                                            ][neighbour[1]],
                                            neighbour_trace["positive_sum"],
                                        )
                                        self.assertEqual(
                                            maps[j][orientation]["signed_response"][
                                                neighbour[0]
                                            ][neighbour[1]],
                                            neighbour_trace["signed_response"],
                                        )
                                    else:
                                        _, _, _, expected_mag = _indep_response_at(
                                            image,
                                            height,
                                            width,
                                            j,
                                            orientation,
                                            neighbour[0],
                                            neighbour[1],
                                        )
                                        self.assertEqual(expected_mag, stored[stored_key])


class B1WidthAndValidationTests(unittest.TestCase):
    def test_logical_width_helpers_match_frozen_formulas(self) -> None:
        for b in (1, 2, 8, 12):
            for j in (1, 2, 3, 4, 7):
                with self.subTest(b=b, j=j):
                    self.assertEqual(b1.half_sum_width(j, b), b + 2 * j - 1)
                    self.assertEqual(b1.signed_response_width(j, b), b + 2 * j)
                    self.assertEqual(b1.magnitude_width(j, b), b + 2 * j - 1)
                    maximum = _indep_n_half(j) * ((1 << b) - 1)
                    self.assertLess(maximum, 1 << b1.half_sum_width(j, b))
                    self.assertLess(maximum, 1 << b1.magnitude_width(j, b))
                    signed_width = b1.signed_response_width(j, b)
                    self.assertGreaterEqual(maximum, 0)
                    self.assertGreaterEqual(-maximum, -(1 << (signed_width - 1)))
                    self.assertLessEqual(maximum, (1 << (signed_width - 1)) - 1)
        with self.assertRaises(ValueError):
            b1.half_sum_width(0, 8)
        with self.assertRaises(ValueError):
            b1.half_sum_width(1, 0)
        with self.assertRaises(TypeError):
            b1.half_sum_width(True, 8)
        with self.assertRaises(TypeError):
            b1.signed_response_width(1.0, 8)
        with self.assertRaises(ValueError):
            b1.signed_response_width(2, -1)
        with self.assertRaises(ValueError):
            b1.magnitude_width(-3, 8)
        with self.assertRaises(TypeError):
            b1.magnitude_width(1, False)

    def test_invalid_images_and_scales_fail_closed(self) -> None:
        with self.assertRaises(ValueError):
            b1.bit_exact_responses([], 8, (1,))
        with self.assertRaises(ValueError):
            b1.bit_exact_responses([[]], 8, (1,))
        with self.assertRaises(ValueError):
            b1.bit_exact_responses([[1, 2], [3]], 8, (1,))
        with self.assertRaises(TypeError):
            b1.bit_exact_responses("not-an-image", 8, (1,))
        with self.assertRaises(TypeError):
            b1.bit_exact_responses([[1.0, 2]], 8, (1,))
        with self.assertRaises(TypeError):
            b1.bit_exact_responses([[True, 0]], 8, (1,))
        with self.assertRaises(TypeError):
            b1.bit_exact_responses([[None, 0]], 8, (1,))
        with self.assertRaises(ValueError):
            b1.bit_exact_responses([[-1, 0]], 8, (1,))
        with self.assertRaises(ValueError):
            b1.bit_exact_responses([[0, 256]], 8, (1,))
        with self.assertRaises(ValueError):
            b1.bit_exact_responses([[0, 0]], 0, (1,))
        with self.assertRaises(TypeError):
            b1.bit_exact_responses([[0, 0]], True, (1,))
        with self.assertRaises(TypeError):
            b1.bit_exact_responses([[0, 0]], 8.0, (1,))
        with self.assertRaises(ValueError):
            b1.bit_exact_responses([[0, 0]], 8, (0,))
        with self.assertRaises(ValueError):
            b1.bit_exact_responses([[0, 0]], 8, (-2,))
        with self.assertRaises(TypeError):
            b1.bit_exact_responses([[0, 0]], 8, (1.0,))
        with self.assertRaises(TypeError):
            b1.bit_exact_responses([[0, 0]], 8, (True,))
        with self.assertRaises(ValueError):
            b1.bit_exact_responses([[0, 0]], 8, ())
        with self.assertRaises(TypeError):
            b1.bit_exact_responses([[0, 0]], 8, "1")
        with self.assertRaises(TypeError):
            b1.bit_exact_responses([[0, 0]], 8, None)
        # Single-scale integer form is accepted and deduplicated/sorted.
        single = b1.bit_exact_responses([[1, 2], [3, 4]], 4, 1)
        self.assertEqual(sorted(single), [1])
        bpm = b1.bit_exact_responses([[1, 2], [3, 4]], 4, (2, 1, 2))
        self.assertEqual(sorted(bpm), [1, 2])

    def test_result_maps_have_documented_shapes_and_pure_ints(self) -> None:
        image = [[1, 2, 3], [4, 5, 6]]
        result = b1.bit_exact_responses(image, 4, (1, 2))
        for j in (1, 2):
            self.assertEqual(set(result[j]), {"H", "V"})
            for orientation in ("H", "V"):
                for field in (
                    "negative_sum",
                    "positive_sum",
                    "signed_response",
                    "magnitude",
                ):
                    grid = result[j][orientation][field]
                    self.assertEqual(len(grid), 2)
                    self.assertEqual(len(grid[0]), 3)
                    self.assertEqual(len(grid[1]), 3)
                    for row in grid:
                        for value in row:
                            self.assertIs(type(value), int)


class B1ByteHygieneTests(unittest.TestCase):
    def test_source_and_test_bytes_are_utf8_lf_single_newline(self) -> None:
        for path in (SCRIPT_PATH, TEST_PATH):
            with self.subTest(path=str(path)):
                raw = path.read_bytes()
                self.assertFalse(
                    raw.startswith(b"\xef\xbb\xbf"), msg=f"BOM found in {path}"
                )
                raw.decode("utf-8")
                self.assertNotIn(b"\r", raw, msg=f"CR byte found in {path}")
                self.assertTrue(raw.endswith(b"\n"), msg=f"missing final LF in {path}")
                self.assertFalse(
                    raw.endswith(b"\n\n"), msg=f"extra final newline in {path}"
                )
                self.assertEqual(
                    len(raw) - len(raw.rstrip(b"\n")),
                    1,
                    msg=f"exactly one final newline required in {path}",
                )


if __name__ == "__main__":
    unittest.main()
