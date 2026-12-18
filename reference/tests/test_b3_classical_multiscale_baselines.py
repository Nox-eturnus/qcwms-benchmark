"""Phase B3 classical multiscale baseline tests (CLASSICAL-BENCH).

Every core score, threshold, tie, boundary, transpose, and translation
expectation below is derived by hand or by small independent
brute-force helpers defined in this file using exact ``Fraction``
arithmetic and an independent reflection/response oracle. The
implementation under test is never used to compute an expected
answer. Matched-chain expectations come from the accepted public B2
module called directly. Provenance expectations resolve against the
frozen ledger ``artifacts/a1_0_source_register.json``. No A7
implementation is imported or called. Only the Python standard
library is used.
"""

from __future__ import annotations

import ast
import json
import math
import unittest
from fractions import Fraction
from pathlib import Path

from scripts import b2_exact_maxima_chain as b2
from scripts import b3_classical_multiscale_baselines as b3

ROOT = Path(__file__).resolve().parents[1]
REGISTER_PATH = ROOT / "artifacts" / "a1_0_source_register.json"
SCRIPT_PATH = ROOT / "scripts" / "b3_classical_multiscale_baselines.py"
TEST_PATH = Path(__file__).resolve()

INT64_MAX = (1 << 63) - 1

METHOD_IDS = (
    "SINGLE_SCALE_HV_RESPONSE",
    "MULTISCALE_ENERGY",
    "SCALE_MULTIPLICATION",
    "CROSS_SCALE_CORRELATION",
    "WTMM_MAXIMA_LINE",
    "MATCHED_DISCRETE_MAXIMA_CHAIN",
)

A5_PRECEDENCE = (
    "SCALE_MULTIPLICATION",
    "CROSS_SCALE_CORRELATION",
    "WTMM_MAXIMA_LINE",
    "MULTISCALE_ENERGY",
)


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


def _indep_magnitudes(
    image: list[list[int]], height: int, width: int, j: int, r: int, c: int
) -> dict[str, int]:
    """Brute-force H/V magnitudes at any integer centre, with multiplicity."""
    h = 1 << (j - 1)
    h_neg = 0
    h_pos = 0
    v_neg = 0
    v_pos = 0
    for dr in range(-h, h):
        rr = _indep_reflect(r + dr, height)
        for dc in range(-h, 0):
            h_neg += image[rr][_indep_reflect(c + dc, width)]
        for dc in range(0, h):
            h_pos += image[rr][_indep_reflect(c + dc, width)]
    for dr in range(-h, 0):
        rr = _indep_reflect(r + dr, height)
        for dc in range(-h, h):
            v_neg += image[rr][_indep_reflect(c + dc, width)]
    for dr in range(0, h):
        rr = _indep_reflect(r + dr, height)
        for dc in range(-h, h):
            v_pos += image[rr][_indep_reflect(c + dc, width)]
    return {"H": abs(h_neg - h_pos), "V": abs(v_neg - v_pos)}


def _indep_threshold_pass(magnitude: int, j: int, b: int, p: int, q: int) -> int:
    n_half = _indep_n_half(j)
    peak = (1 << b) - 1
    return 1 if q * magnitude >= p * n_half * peak else 0


def _indep_local_max(
    image: list[list[int]],
    height: int,
    width: int,
    j: int,
    orientation: str,
    r: int,
    c: int,
    b: int,
    p: int,
    q: int,
) -> tuple[int, int, int, int]:
    """Return (threshold_pass, neg_mag, pos_mag, local_max) independently."""
    centre = _indep_magnitudes(image, height, width, j, r, c)[orientation]
    threshold_pass = _indep_threshold_pass(centre, j, b, p, q)
    dr, dc = (0, 1) if orientation == "H" else (1, 0)
    neg = _indep_magnitudes(image, height, width, j, r - dr, c - dc)[orientation]
    pos = _indep_magnitudes(image, height, width, j, r + dr, c + dc)[orientation]
    local = 1 if (threshold_pass == 1 and centre >= neg and centre > pos) else 0
    return threshold_pass, neg, pos, local


def _oracle_scores(
    image: list[list[int]],
    bit_depth: int,
    j_max: int,
    p: int,
    q: int,
) -> dict[str, dict[str, list[list[Fraction]]]]:
    """Independent exact Fraction scores for the five rational methods."""
    height = len(image)
    width = len(image[0])
    peak = (1 << bit_depth) - 1
    denoms = {j: _indep_n_half(j) * peak for j in range(1, j_max + 1)}
    out: dict[str, dict[str, list[list[Fraction]]]] = {}
    for method in (
        "SINGLE_SCALE_HV_RESPONSE",
        "MULTISCALE_ENERGY",
        "SCALE_MULTIPLICATION",
        "CROSS_SCALE_CORRELATION",
        "WTMM_MAXIMA_LINE",
    ):
        out[method] = {
            "H": [[Fraction(0)] * width for _ in range(height)],
            "V": [[Fraction(0)] * width for _ in range(height)],
        }
    for r in range(height):
        for c in range(width):
            mags = {
                j: _indep_magnitudes(image, height, width, j, r, c)
                for j in range(1, j_max + 1)
            }
            for orientation in ("H", "V"):
                norm = {j: Fraction(mags[j][orientation], denoms[j]) for j in mags}
                out["SINGLE_SCALE_HV_RESPONSE"][orientation][r][c] = norm[1]
                out["MULTISCALE_ENERGY"][orientation][r][c] = sum(
                    (norm[j] * norm[j] for j in range(1, j_max + 1)), Fraction(0)
                )
                product = Fraction(1)
                for j in range(1, j_max + 1):
                    product *= norm[j]
                out["SCALE_MULTIPLICATION"][orientation][r][c] = product
                corr = Fraction(0)
                for j in range(1, j_max):
                    corr += norm[j] * norm[j + 1]
                out["CROSS_SCALE_CORRELATION"][orientation][r][c] = corr
                line = 0
                for j in range(1, j_max + 1):
                    line += _indep_local_max(
                        image, height, width, j, orientation, r, c,
                        bit_depth, p, q,
                    )[3]
                out["WTMM_MAXIMA_LINE"][orientation][r][c] = Fraction(line)
    return out


def _oracle_thresholds(j_max: int, p: int, q: int) -> dict[str, Fraction]:
    return {
        "SINGLE_SCALE_HV_RESPONSE": Fraction(p, q),
        "MULTISCALE_ENERGY": Fraction(j_max * p * p, q * q),
        "SCALE_MULTIPLICATION": Fraction(p ** j_max, q ** j_max),
        "CROSS_SCALE_CORRELATION": Fraction((j_max - 1) * p * p, q * q),
        "WTMM_MAXIMA_LINE": Fraction(j_max),
    }


def _oracle_marks(
    scores: dict[str, dict[str, list[list[Fraction]]]],
    thresholds: dict[str, Fraction],
    height: int,
    width: int,
) -> dict[str, dict[str, list[list[int]]]]:
    marks: dict[str, dict[str, list[list[int]]]] = {}
    for method, orientations in scores.items():
        marks[method] = {}
        for orientation in ("H", "V"):
            grid = [[0] * width for _ in range(height)]
            for r in range(height):
                for c in range(width):
                    grid[r][c] = 1 if orientations[orientation][r][c] >= thresholds[method] else 0
            marks[method][orientation] = grid
    return marks


def _run_b3(image: list[list[int]], **kwargs: object) -> dict:
    base: dict[str, object] = {
        "bit_depth": 8,
        "j_max": 2,
        "lambda_numerator": 1,
        "lambda_denominator": 8,
        "weight_family": "UNIFORM",
        "coverage_numerator": 1,
        "coverage_denominator": 2,
        "sign_policy": "OFF",
        "fine_floor": "OFF",
    }
    base.update(kwargs)
    return b3.classical_multiscale_baselines(image, **base)  # type: ignore[arg-type]


def _vertical_step(height: int = 8, width: int = 8, low: int = 0, high: int = 200) -> list[list[int]]:
    return [[low if c < width // 2 else high for c in range(width)] for _ in range(height)]


def _horizontal_step(height: int = 8, width: int = 8, low: int = 0, high: int = 200) -> list[list[int]]:
    return [[low if r < height // 2 else high for _ in range(width)] for r in range(height)]


def _transpose(image: list[list[int]]) -> list[list[int]]:
    return [list(row) for row in zip(*image)]


def _load_register() -> dict:
    return json.loads(REGISTER_PATH.read_bytes().decode("utf-8"))


class B3HandComputedTests(unittest.TestCase):
    def test_singleton_row_hand_computed_all_methods(self) -> None:
        # 1x2 singleton-axis image; every value below was derived by hand
        # in the review notes (b=1, J=2, lambda=1/2, UNIFORM, 1/2, OFF,
        # OFF). Each scale-1 half holds n_half(1)=2 samples (two
        # reflected rows times one column), so H magnitudes are [0, 2].
        image = [[0, 1]]
        result = _run_b3(
            image,
            bit_depth=1,
            j_max=2,
            lambda_numerator=1,
            lambda_denominator=2,
            weight_family="UNIFORM",
            coverage_numerator=1,
            coverage_denominator=2,
            sign_policy="OFF",
            fine_floor="OFF",
        )
        node = result["methods"]["SINGLE_SCALE_HV_RESPONSE"]
        self.assertEqual(node["scores"]["H"], [[(0, 1), (1, 1)]])
        self.assertEqual(node["scores"]["V"], [[(0, 1), (0, 1)]])
        self.assertEqual(node["scores"]["combined"], [[(0, 1), (1, 1)]])
        self.assertEqual(node["orientation_marks"]["H"], [[0, 1]])
        self.assertEqual(node["orientation_marks"]["V"], [[0, 0]])
        self.assertEqual(node["final_mark"], [[0, 1]])
        node = result["methods"]["MULTISCALE_ENERGY"]
        self.assertEqual(node["scores"]["H"], [[(0, 1), (2, 1)]])
        self.assertEqual(node["scores"]["V"], [[(0, 1), (0, 1)]])
        self.assertEqual(node["orientation_marks"]["H"], [[0, 1]])
        self.assertEqual(node["orientation_marks"]["V"], [[0, 0]])
        self.assertEqual(node["final_mark"], [[0, 1]])
        node = result["methods"]["SCALE_MULTIPLICATION"]
        self.assertEqual(node["scores"]["H"], [[(0, 1), (1, 1)]])
        self.assertEqual(node["orientation_marks"]["H"], [[0, 1]])
        self.assertEqual(node["final_mark"], [[0, 1]])
        node = result["methods"]["CROSS_SCALE_CORRELATION"]
        self.assertEqual(node["scores"]["H"], [[(0, 1), (1, 1)]])
        self.assertEqual(node["orientation_marks"]["H"], [[0, 1]])
        self.assertEqual(node["final_mark"], [[0, 1]])
        node = result["methods"]["WTMM_MAXIMA_LINE"]
        self.assertEqual(node["scores"]["H"], [[(0, 1), (2, 1)]])
        self.assertEqual(node["scores"]["V"], [[(0, 1), (0, 1)]])
        self.assertEqual(node["orientation_marks"]["H"], [[0, 1]])
        self.assertEqual(node["final_mark"], [[0, 1]])
        node = result["methods"]["MATCHED_DISCRETE_MAXIMA_CHAIN"]
        self.assertEqual(node["scores"]["H"], [[(0, 1), (2, 1)]])
        self.assertEqual(node["orientation_marks"]["H"], [[0, 1]])
        self.assertEqual(node["orientation_marks"]["V"], [[0, 0]])
        self.assertEqual(node["final_mark"], [[0, 1]])
        expected_thresholds = {
            "SINGLE_SCALE_HV_RESPONSE": (1, 2),
            "MULTISCALE_ENERGY": (1, 2),
            "SCALE_MULTIPLICATION": (1, 4),
            "CROSS_SCALE_CORRELATION": (1, 4),
            "WTMM_MAXIMA_LINE": (2, 1),
            "MATCHED_DISCRETE_MAXIMA_CHAIN": (1, 1),
        }
        for method, pair in expected_thresholds.items():
            with self.subTest(method=method):
                self.assertEqual(result["methods"][method]["metadata"]["threshold"], pair)

    def test_saturation_exact_equality_marks(self) -> None:
        # lambda=1/1: every normalized score is bounded above by its
        # threshold, with exact equality (hence marks 1) at the saturated
        # step location c=1 and strict below-boundary zeros at c=0.
        # H magnitudes are [0, 2] at scale 1 and [0, 8] at scale 2, so
        # a_1 = a_2 = 1 at c=1 for H and 0 elsewhere/V.
        image = [[0, 1]]
        result = _run_b3(
            image,
            bit_depth=1,
            j_max=2,
            lambda_numerator=1,
            lambda_denominator=1,
            weight_family="UNIFORM",
            coverage_numerator=1,
            coverage_denominator=2,
            sign_policy="OFF",
            fine_floor="OFF",
        )
        expected_scores = {
            "SINGLE_SCALE_HV_RESPONSE": (1, 1),
            "MULTISCALE_ENERGY": (2, 1),
            "SCALE_MULTIPLICATION": (1, 1),
            "CROSS_SCALE_CORRELATION": (1, 1),
            "WTMM_MAXIMA_LINE": (2, 1),
            "MATCHED_DISCRETE_MAXIMA_CHAIN": (2, 1),
        }
        expected_thresholds = {
            "SINGLE_SCALE_HV_RESPONSE": (1, 1),
            "MULTISCALE_ENERGY": (2, 1),
            "SCALE_MULTIPLICATION": (1, 1),
            "CROSS_SCALE_CORRELATION": (1, 1),
            "WTMM_MAXIMA_LINE": (2, 1),
            "MATCHED_DISCRETE_MAXIMA_CHAIN": (1, 1),
        }
        for method, score in expected_scores.items():
            with self.subTest(method=method):
                node = result["methods"][method]
                self.assertEqual(node["scores"]["H"][0][1], score)
                self.assertEqual(node["scores"]["H"][0][0], (0, 1))
                self.assertEqual(node["metadata"]["threshold"], expected_thresholds[method])
                self.assertEqual(node["orientation_marks"]["H"][0][1], 1)
                self.assertEqual(node["orientation_marks"]["H"][0][0], 0)
                self.assertEqual(node["final_mark"][0], [0, 1])
        # Above-boundary evidence comes from the lambda=1/2 hand case,
        # where energy reaches (2, 1) against threshold (1, 2).
        above = _run_b3(
            [[0, 1]],
            bit_depth=1,
            j_max=2,
            lambda_numerator=1,
            lambda_denominator=2,
            weight_family="UNIFORM",
            coverage_numerator=1,
            coverage_denominator=2,
            sign_policy="OFF",
            fine_floor="OFF",
        )
        self.assertEqual(
            above["methods"]["MULTISCALE_ENERGY"]["scores"]["H"][0][1], (2, 1)
        )
        self.assertEqual(
            above["methods"]["MULTISCALE_ENERGY"]["orientation_marks"]["H"][0][1], 1
        )

    def test_single_scale_pm_one_around_equality(self) -> None:
        # b=2, lambda=1/3: d_1 = 2*3 = 6, so the single-scale bound is
        # A>=2. Each V half holds two reflected samples of one column,
        # hence A = 2*|top - bottom| is even: A=0 stays unmarked (below),
        # A=2 marks (equality), A=4 marks (above).
        kwargs: dict[str, object] = {
            "bit_depth": 2,
            "j_max": 2,
            "lambda_numerator": 1,
            "lambda_denominator": 3,
            "weight_family": "UNIFORM",
            "coverage_numerator": 1,
            "coverage_denominator": 2,
            "sign_policy": "OFF",
            "fine_floor": "OFF",
        }
        below = b3.classical_multiscale_baselines([[0], [1], [2]], **kwargs)  # type: ignore[arg-type]
        single = below["methods"]["SINGLE_SCALE_HV_RESPONSE"]
        self.assertEqual(single["scores"]["V"][0], [(0, 1)])
        self.assertEqual(single["orientation_marks"]["V"][0], [0])
        self.assertEqual(single["scores"]["V"][1], [(1, 3)])
        self.assertEqual(single["orientation_marks"]["V"][1], [1])
        above = b3.classical_multiscale_baselines([[0], [2], [2]], **kwargs)  # type: ignore[arg-type]
        single_above = above["methods"]["SINGLE_SCALE_HV_RESPONSE"]
        self.assertEqual(single_above["scores"]["V"][1], [(2, 3)])
        self.assertEqual(single_above["orientation_marks"]["V"][1], [1])


class B3OracleAgreementTests(unittest.TestCase):
    def _check_oracle_case(
        self,
        image: list[list[int]],
        bit_depth: int,
        j_max: int,
        p: int,
        q: int,
    ) -> None:
        height = len(image)
        width = len(image[0])
        result = _run_b3(
            image,
            bit_depth=bit_depth,
            j_max=j_max,
            lambda_numerator=p,
            lambda_denominator=q,
        )
        scores = _oracle_scores(image, bit_depth, j_max, p, q)
        thresholds = _oracle_thresholds(j_max, p, q)
        marks = _oracle_marks(scores, thresholds, height, width)
        for method in (
            "SINGLE_SCALE_HV_RESPONSE",
            "MULTISCALE_ENERGY",
            "SCALE_MULTIPLICATION",
            "CROSS_SCALE_CORRELATION",
            "WTMM_MAXIMA_LINE",
        ):
            node = result["methods"][method]
            for orientation in ("H", "V"):
                for r in range(height):
                    for c in range(width):
                        with self.subTest(
                            method=method, orientation=orientation, r=r, c=c
                        ):
                            pair = node["scores"][orientation][r][c]
                            self.assertEqual(Fraction(pair[0], pair[1]), scores[method][orientation][r][c])
                            self.assertEqual(
                                node["orientation_marks"][orientation][r][c],
                                marks[method][orientation][r][c],
                            )
                            expected_combined = max(
                                scores[method]["H"][r][c], scores[method]["V"][r][c]
                            )
                            combined = node["scores"]["combined"][r][c]
                            self.assertEqual(
                                Fraction(combined[0], combined[1]), expected_combined
                            )
                            self.assertEqual(
                                node["final_mark"][r][c],
                                1
                                if (
                                    marks[method]["H"][r][c] == 1
                                    or marks[method]["V"][r][c] == 1
                                )
                                else 0,
                            )
            with self.subTest(method=method + "/threshold"):
                threshold = node["metadata"]["threshold"]
                self.assertEqual(
                    Fraction(threshold[0], threshold[1]), thresholds[method]
                )

    def test_constant_vertical_horizontal_steps(self) -> None:
        self._check_oracle_case([[0] * 4 for _ in range(4)], 3, 2, 1, 8)
        self._check_oracle_case(_vertical_step(), 8, 2, 1, 8)
        self._check_oracle_case(_horizontal_step(), 8, 2, 1, 8)
        self._check_oracle_case(_vertical_step(6, 10, 5, 60), 6, 3, 1, 4)

    def test_impulse_texture_rectangle(self) -> None:
        impulse = [[0] * 5 for _ in range(5)]
        impulse[2][2] = 15
        self._check_oracle_case(impulse, 4, 2, 1, 8)
        texture = [[(r * 3 + c * 5) % 16 for c in range(7)] for r in range(5)]
        self._check_oracle_case(texture, 4, 3, 3, 8)
        rectangle = [[0] * 9 for _ in range(7)]
        for r in range(2, 5):
            for c in range(3, 7):
                rectangle[r][c] = 100
        self._check_oracle_case(rectangle, 8, 3, 1, 8)

    def test_singleton_axis_and_support_wider_than_axis(self) -> None:
        self._check_oracle_case([[1, 4, 2, 7, 3]], 3, 2, 1, 4)
        self._check_oracle_case([[2], [6], [1], [5], [3]], 3, 2, 1, 4)
        self._check_oracle_case([[0, 3], [2, 1]], 2, 3, 1, 8)
        self._check_oracle_case([[5]], 3, 2, 1, 2)

    def test_a5_frozen_operating_point_supported(self) -> None:
        image = [[(r * 7 + c * 3) % 64 for c in range(6)] for r in range(6)]
        self._check_oracle_case(image, 8, 3, 1, 4)
        result = b3.classical_multiscale_baselines(
            image, 8, 3, 1, 4, "COARSE_LINEAR", 1, 2, "OFF", "OFF"
        )
        self.assertEqual(result["configuration"]["weights"], [1, 2, 3])
        self.assertEqual(result["configuration"]["lambda"], "1/4")
        self.assertEqual(result["configuration"]["coverage"], "1/2")


class B3MatchedAgreementTests(unittest.TestCase):
    def _check_matched_case(self, image: list[list[int]], **kwargs: object) -> None:
        height = len(image)
        width = len(image[0])
        base: dict[str, object] = {
            "bit_depth": 8,
            "j_max": 2,
            "lambda_numerator": 1,
            "lambda_denominator": 8,
            "weight_family": "UNIFORM",
            "coverage_numerator": 1,
            "coverage_denominator": 2,
            "sign_policy": "OFF",
            "fine_floor": "OFF",
        }
        base.update(kwargs)
        result = b3.classical_multiscale_baselines(image, **base)  # type: ignore[arg-type]
        direct = b2.exact_maxima_chain(image, **base)  # type: ignore[arg-type]
        node = result["methods"]["MATCHED_DISCRETE_MAXIMA_CHAIN"]
        for orientation in ("H", "V"):
            for r in range(height):
                for c in range(width):
                    with self.subTest(orientation=orientation, r=r, c=c):
                        pair = node["scores"][orientation][r][c]
                        self.assertEqual(pair, (direct["scores"][orientation][r][c], 1))
                        self.assertEqual(
                            node["orientation_marks"][orientation][r][c],
                            direct["orientation_marks"][orientation][r][c],
                        )
                        self.assertEqual(
                            node["final_mark"][r][c], direct["g_t"][r][c]
                        )
                        combined = node["scores"]["combined"][r][c]
                        self.assertEqual(
                            combined,
                            (
                                max(
                                    direct["scores"]["H"][r][c],
                                    direct["scores"]["V"][r][c],
                                ),
                                1,
                            ),
                        )
        self.assertEqual(
            node["metadata"]["threshold"], (direct["configuration"]["l_min"], 1)
        )
        # Debugging node carries the complete direct result with equal values.
        self.assertEqual(result["matched_b2"]["configuration"], direct["configuration"])
        self.assertEqual(result["matched_b2"]["g_t"], direct["g_t"])
        self.assertEqual(result["matched_b2"]["scores"], direct["scores"])
        self.assertEqual(
            result["matched_b2"]["orientation_marks"], direct["orientation_marks"]
        )

    def test_matched_agrees_on_panel_cases(self) -> None:
        self._check_matched_case(_vertical_step())
        self._check_matched_case(_horizontal_step(5, 7))
        impulse = [[0] * 5 for _ in range(5)]
        impulse[2][2] = 15
        self._check_matched_case(impulse, bit_depth=4)
        self._check_matched_case([[0, 3], [2, 1]], bit_depth=2, j_max=3)

    def test_matched_agrees_at_a5_point_and_policy_alternatives(self) -> None:
        image = [[(r * 5 + c * 11) % 128 for c in range(6)] for r in range(6)]
        self._check_matched_case(
            image,
            bit_depth=8,
            j_max=3,
            lambda_numerator=1,
            lambda_denominator=4,
            weight_family="COARSE_LINEAR",
            coverage_numerator=1,
            coverage_denominator=2,
            sign_policy="OFF",
            fine_floor="OFF",
        )
        self._check_matched_case(
            image,
            bit_depth=8,
            j_max=3,
            lambda_numerator=1,
            lambda_denominator=4,
            weight_family="COARSE_LINEAR",
            coverage_numerator=1,
            coverage_denominator=2,
            sign_policy="ANCHOR_FINE",
            fine_floor="ON_AT_PRIMARY_THRESHOLD",
        )
        texture = [[(r * 3 + c) % 16 for c in range(5)] for r in range(4)]
        self._check_matched_case(
            texture,
            bit_depth=4,
            j_max=2,
            lambda_numerator=3,
            lambda_denominator=8,
            weight_family="COARSE_LINEAR",
            coverage_numerator=3,
            coverage_denominator=4,
            sign_policy="ANCHOR_FINE",
            fine_floor="OFF",
        )


class B3WtmmAgreementTests(unittest.TestCase):
    def test_wtmm_matches_b2_local_max_evidence_full_lattice(self) -> None:
        cases = [
            (_vertical_step(), {"bit_depth": 8}),
            (_horizontal_step(5, 7), {"bit_depth": 8, "j_max": 3}),
            ([[0, 0, 1, 0, 0]], {"bit_depth": 1}),
        ]
        for image, extra in cases:
            with self.subTest(image=image[0][:4]):
                kwargs: dict[str, object] = {
                    "bit_depth": 8,
                    "j_max": 2,
                    "lambda_numerator": 1,
                    "lambda_denominator": 8,
                    "weight_family": "UNIFORM",
                    "coverage_numerator": 1,
                    "coverage_denominator": 2,
                    "sign_policy": "OFF",
                    "fine_floor": "OFF",
                }
                kwargs.update(extra)
                result = b3.classical_multiscale_baselines(image, **kwargs)  # type: ignore[arg-type]
                height = len(image)
                width = len(image[0])
                node = result["methods"]["WTMM_MAXIMA_LINE"]
                matched = result["matched_b2"]
                for orientation in ("H", "V"):
                    for r in range(height):
                        for c in range(width):
                            with self.subTest(orientation=orientation, r=r, c=c):
                                line = 0
                                for j in range(1, int(kwargs["j_max"]) + 1):
                                    stored = matched["per_scale"][j][orientation]["local_maximum"][r][c]
                                    exposed = result["local_maxima"][j][orientation]["local_maximum"][r][c]
                                    self.assertEqual(exposed, stored)
                                    line += stored
                                self.assertEqual(node["scores"][orientation][r][c], (line, 1))
                                self.assertEqual(
                                    node["orientation_marks"][orientation][r][c],
                                    1 if line >= int(kwargs["j_max"]) else 0,
                                )

    def test_wtmm_tie_polarity_and_true_boundary_neighbours(self) -> None:
        # Unit ramp: H magnitudes form the plateau [0, 2, 2, 2, 2] at
        # scale 1 (two reflected samples per half). The weak-negative /
        # strict-positive tie rule keeps only the positive-direction
        # endpoint of the eligible plateau.
        image = [[0, 1, 2, 3, 4]]
        result = _run_b3(image, bit_depth=3, j_max=2)
        maxima = result["local_maxima"][1]["H"]["local_maximum"]
        self.assertEqual(maxima[0], [0, 0, 0, 0, 1])
        # Corner centres use true reflected-support neighbours, verified
        # against the independent oracle on a support-wide tiny lattice.
        tiny = [[0, 3], [2, 1]]
        check = _run_b3(tiny, bit_depth=2, j_max=3)
        height = len(tiny)
        width = len(tiny[0])
        for j in (1, 2, 3):
            for orientation in ("H", "V"):
                for r in range(height):
                    for c in range(width):
                        with self.subTest(j=j, orientation=orientation, r=r, c=c):
                            expected = _indep_local_max(
                                tiny, height, width, j, orientation, r, c, 2, 1, 8
                            )
                            exposed = check["local_maxima"][j][orientation]
                            self.assertEqual(exposed["threshold_pass"][r][c], expected[0])
                            self.assertEqual(
                                exposed["negative_neighbour_magnitude"][r][c], expected[1]
                            )
                            self.assertEqual(
                                exposed["positive_neighbour_magnitude"][r][c], expected[2]
                            )
                            self.assertEqual(exposed["local_maximum"][r][c], expected[3])


class B3A7ReproductionTests(unittest.TestCase):
    def _check_a7_point(self, image: list[list[int]], bit_depth: int) -> None:
        height = len(image)
        width = len(image[0])
        j_max = 3
        p, q = 1, 8
        result = b3.classical_multiscale_baselines(
            image, bit_depth, j_max, p, q, "UNIFORM", 1, 2, "OFF", "OFF"
        )
        scores = _oracle_scores(image, bit_depth, j_max, p, q)
        thresholds = _oracle_thresholds(j_max, p, q)
        # Spelled-out A7 formulas at J=3, lambda=1/8.
        self.assertEqual(thresholds["SCALE_MULTIPLICATION"], Fraction(1, 512))
        self.assertEqual(thresholds["CROSS_SCALE_CORRELATION"], Fraction(1, 32))
        self.assertEqual(thresholds["MULTISCALE_ENERGY"], Fraction(3, 64))
        for method in (
            "SCALE_MULTIPLICATION",
            "CROSS_SCALE_CORRELATION",
            "WTMM_MAXIMA_LINE",
            "MULTISCALE_ENERGY",
        ):
            node = result["methods"][method]
            for r in range(height):
                for c in range(width):
                    with self.subTest(method=method, r=r, c=c):
                        pair = node["scores"]["H"][r][c]
                        self.assertEqual(
                            Fraction(pair[0], pair[1]), scores[method]["H"][r][c]
                        )
                        pair_v = node["scores"]["V"][r][c]
                        self.assertEqual(
                            Fraction(pair_v[0], pair_v[1]), scores[method]["V"][r][c]
                        )
                        expect_h = 1 if scores[method]["H"][r][c] >= thresholds[method] else 0
                        expect_v = 1 if scores[method]["V"][r][c] >= thresholds[method] else 0
                        self.assertEqual(node["orientation_marks"]["H"][r][c], expect_h)
                        self.assertEqual(node["orientation_marks"]["V"][r][c], expect_v)
                        self.assertEqual(
                            node["final_mark"][r][c], 1 if (expect_h or expect_v) else 0
                        )

    def test_a7_formulas_and_marks_reproduced(self) -> None:
        self._check_a7_point(_vertical_step(), 8)
        self._check_a7_point(_horizontal_step(6, 6), 8)
        rectangle = [[0] * 8 for _ in range(8)]
        for r in range(2, 6):
            for c in range(2, 6):
                rectangle[r][c] = 120
        self._check_a7_point(rectangle, 8)
        impulse = [[0] * 7 for _ in range(7)]
        impulse[3][3] = 255
        self._check_a7_point(impulse, 8)


class B3ExactArithmeticTests(unittest.TestCase):
    def test_large_integers_beyond_float_precision(self) -> None:
        bit_depth = 70
        maximum = (1 << bit_depth) - 1
        self.assertGreater(maximum, INT64_MAX)
        # A_1 = 2*(maximum-1) against d_1 = 2*maximum reduces to the
        # canonical pair (maximum-1, maximum): its parts are far beyond
        # float precision yet stay exact as integers.
        image = [[0, maximum - 1]]
        result = _run_b3(image, bit_depth=bit_depth, j_max=2)
        single = result["methods"]["SINGLE_SCALE_HV_RESPONSE"]
        self.assertEqual(single["scores"]["H"][0][1], (maximum - 1, maximum))
        self.assertNotEqual(maximum - 1, maximum)
        self.assertEqual(float(maximum - 1), float(maximum))
        seen_large = False
        for method, node in result["methods"].items():
            for role in ("H", "V", "combined"):
                grid = node["scores"][role]
                for row in grid:
                    for pair in row:
                        num, den = pair
                        self.assertIs(type(num), int)
                        self.assertIs(type(den), int)
                        self.assertGreater(den, 0)
                        self.assertEqual(math.gcd(num, den), 1)
                        if num > (1 << 53) or den > (1 << 53):
                            seen_large = True
            with self.subTest(method=method):
                threshold = node["metadata"]["threshold"]
                self.assertIs(type(threshold[0]), int)
                self.assertIs(type(threshold[1]), int)
                self.assertGreater(threshold[1], 0)
                self.assertEqual(math.gcd(threshold[0], threshold[1]), 1)
        self.assertTrue(seen_large)
        # Exact oracle agreement still holds far beyond float range.
        scores = _oracle_scores(image, bit_depth, 2, 1, 8)
        for r in range(1):
            for c in range(2):
                pair = single["scores"]["H"][r][c]
                self.assertEqual(Fraction(pair[0], pair[1]), scores["SINGLE_SCALE_HV_RESPONSE"]["H"][r][c])

    def test_no_floating_point_arithmetic_in_module(self) -> None:
        source = SCRIPT_PATH.read_bytes().decode("utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Div):
                self.fail("true division (/) found; exact integer arithmetic only")
            if isinstance(node, ast.Call):
                func = node.func
                name = ""
                if isinstance(func, ast.Name):
                    name = func.id
                elif isinstance(func, ast.Attribute):
                    name = func.attr
                self.assertNotIn(name, ("float", "double"))
        lowered = source.lower()
        self.assertNotIn("numpy", lowered)

    def test_no_third_party_or_private_helpers(self) -> None:
        source = SCRIPT_PATH.read_bytes().decode("utf-8")
        self.assertNotIn("numpy", source.lower())
        self.assertNotIn("a7_development_pilot", source)
        self.assertIn("b1_bit_exact_response", source)
        self.assertIn("b2_exact_maxima_chain", source)


class B3InvarianceTests(unittest.TestCase):
    def test_constant_image_zero_behavior(self) -> None:
        result = _run_b3([[0] * 5 for _ in range(4)], bit_depth=4, j_max=3)
        for method, node in result["methods"].items():
            with self.subTest(method=method):
                for role in ("H", "V", "combined"):
                    for row in node["scores"][role]:
                        self.assertEqual(row, [(0, 1)] * len(row))
                for orientation in ("H", "V"):
                    for row in node["orientation_marks"][orientation]:
                        self.assertEqual(row, [0] * len(row))
                for row in node["final_mark"]:
                    self.assertEqual(row, [0] * len(row))

    def test_intensity_offset_invariance_within_domain(self) -> None:
        base = [
            [1, 2, 3, 4, 5],
            [5, 4, 3, 2, 1],
            [0, 1, 2, 3, 4],
            [4, 3, 2, 1, 0],
        ]
        shifted = [[value + 3 for value in row] for row in base]
        kwargs: dict[str, object] = {
            "bit_depth": 4,
            "j_max": 2,
            "lambda_numerator": 1,
            "lambda_denominator": 8,
            "weight_family": "UNIFORM",
            "coverage_numerator": 1,
            "coverage_denominator": 2,
            "sign_policy": "ANCHOR_FINE",
            "fine_floor": "OFF",
        }
        base_result = b3.classical_multiscale_baselines(base, **kwargs)  # type: ignore[arg-type]
        shifted_result = b3.classical_multiscale_baselines(shifted, **kwargs)  # type: ignore[arg-type]
        for method, node in base_result["methods"].items():
            other = shifted_result["methods"][method]
            with self.subTest(method=method):
                self.assertEqual(other["scores"], node["scores"])
                self.assertEqual(other["orientation_marks"], node["orientation_marks"])
                self.assertEqual(other["final_mark"], node["final_mark"])

    def test_positive_scaling_before_clipping(self) -> None:
        base = [
            [1, 2, 3],
            [3, 2, 1],
            [0, 2, 4],
        ]
        scaled = [[value * 2 for value in row] for row in base]
        result = _run_b3(scaled, bit_depth=4, j_max=2)
        scores = _oracle_scores(scaled, 4, 2, 1, 8)
        single = result["methods"]["SINGLE_SCALE_HV_RESPONSE"]
        for r in range(3):
            for c in range(3):
                pair = single["scores"]["H"][r][c]
                self.assertEqual(
                    Fraction(pair[0], pair[1]),
                    scores["SINGLE_SCALE_HV_RESPONSE"]["H"][r][c],
                )
        # Out-of-range scaled input is rejected, never clipped.
        with self.assertRaises(ValueError):
            _run_b3([[10, 12], [14, 20]], bit_depth=4, j_max=2)

    def test_h_v_transpose_all_methods(self) -> None:
        image = [[(r * 5 + c) % 8 for c in range(5)] for r in range(4)]
        transposed = _transpose(image)
        kwargs: dict[str, object] = {
            "bit_depth": 4,
            "j_max": 2,
            "lambda_numerator": 1,
            "lambda_denominator": 8,
            "weight_family": "COARSE_LINEAR",
            "coverage_numerator": 1,
            "coverage_denominator": 2,
            "sign_policy": "ANCHOR_FINE",
            "fine_floor": "OFF",
        }
        maps = b3.classical_multiscale_baselines(image, **kwargs)  # type: ignore[arg-type]
        flipped = b3.classical_multiscale_baselines(transposed, **kwargs)  # type: ignore[arg-type]
        for method, node in maps["methods"].items():
            other = flipped["methods"][method]
            with self.subTest(method=method):
                for r in range(4):
                    for c in range(5):
                        self.assertEqual(node["scores"]["H"][r][c], other["scores"]["V"][c][r])
                        self.assertEqual(node["scores"]["V"][r][c], other["scores"]["H"][c][r])
                        self.assertEqual(node["scores"]["combined"][r][c], other["scores"]["combined"][c][r])
                        self.assertEqual(
                            node["orientation_marks"]["H"][r][c],
                            other["orientation_marks"]["V"][c][r],
                        )
                        self.assertEqual(
                            node["orientation_marks"]["V"][r][c],
                            other["orientation_marks"]["H"][c][r],
                        )
                        self.assertEqual(node["final_mark"][r][c], other["final_mark"][c][r])

    def test_registered_interior_translation_all_methods(self) -> None:
        height = width = 12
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
        kwargs: dict[str, object] = {
            "bit_depth": 4,
            "j_max": 2,
            "lambda_numerator": 1,
            "lambda_denominator": 16,
            "weight_family": "UNIFORM",
            "coverage_numerator": 1,
            "coverage_denominator": 2,
            "sign_policy": "ANCHOR_FINE",
            "fine_floor": "ON_AT_PRIMARY_THRESHOLD",
        }
        base_maps = b3.classical_multiscale_baselines(base, **kwargs)  # type: ignore[arg-type]
        moved_maps = b3.classical_multiscale_baselines(moved, **kwargs)  # type: ignore[arg-type]
        pairs = [(5, 5), (5, 6), (6, 5), (7, 5)]
        largest_h = 1 << (2 - 1)
        for r, c in pairs:
            target = (r + drift[0], c + drift[1])
            for centre in ((r, c), target):
                for dr in range(-largest_h, largest_h):
                    for dc in range(-largest_h, largest_h):
                        with self.subTest(centre=centre, dr=dr, dc=dc):
                            self.assertGreaterEqual(centre[0] + dr, 0)
                            self.assertLess(centre[0] + dr, height)
                            self.assertGreaterEqual(centre[1] + dc, 0)
                            self.assertLess(centre[1] + dc, width)
            for method, node in base_maps["methods"].items():
                other = moved_maps["methods"][method]
                with self.subTest(pair=((r, c), target), method=method):
                    for orientation in ("H", "V"):
                        self.assertEqual(
                            other["scores"][orientation][target[0]][target[1]],
                            node["scores"][orientation][r][c],
                        )
                        self.assertEqual(
                            other["orientation_marks"][orientation][target[0]][target[1]],
                            node["orientation_marks"][orientation][r][c],
                        )
                    self.assertEqual(
                        other["final_mark"][target[0]][target[1]],
                        node["final_mark"][r][c],
                    )


class B3InvalidInputTests(unittest.TestCase):
    def test_panel_scale_rejected(self) -> None:
        image = [[1, 2], [3, 4]]
        for bad_j in (0, 1, -2):
            with self.subTest(j_max=bad_j):
                with self.assertRaises(ValueError):
                    _run_b3(image, j_max=bad_j)
        for bad_j in (True, 2.0, "2", None):
            with self.subTest(j_max=bad_j):
                with self.assertRaises(TypeError):
                    _run_b3(image, j_max=bad_j)  # type: ignore[arg-type]

    def test_boolean_float_and_range_rejection(self) -> None:
        image = [[1, 2], [3, 4]]
        with self.assertRaises(TypeError):
            _run_b3(image, bit_depth=True)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            _run_b3(image, bit_depth=8.0)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            _run_b3(image, bit_depth=0)
        with self.assertRaises(ValueError):
            _run_b3(image, lambda_numerator=2, lambda_denominator=4)
        with self.assertRaises(ValueError):
            _run_b3(image, lambda_numerator=3, lambda_denominator=2)
        with self.assertRaises(ValueError):
            _run_b3(image, lambda_numerator=0)
        with self.assertRaises(TypeError):
            _run_b3(image, lambda_numerator=True)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            _run_b3(image, lambda_denominator=8.0)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            _run_b3(image, coverage_numerator=2, coverage_denominator=4)
        with self.assertRaises(ValueError):
            _run_b3(image, coverage_numerator=0)
        with self.assertRaises(ValueError):
            _run_b3(image, weight_family="LINEAR")
        with self.assertRaises(ValueError):
            _run_b3(image, weight_family="uniform")
        with self.assertRaises(TypeError):
            _run_b3(image, weight_family=123)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            _run_b3(image, sign_policy="off")
        with self.assertRaises(ValueError):
            _run_b3(image, fine_floor="on")
        with self.assertRaises(TypeError):
            _run_b3(image, sign_policy=None)  # type: ignore[arg-type]

    def test_malformed_images_and_samples_rejected(self) -> None:
        with self.assertRaises(ValueError):
            _run_b3([])
        with self.assertRaises(ValueError):
            _run_b3([[]])
        with self.assertRaises(ValueError):
            _run_b3([[1, 2], [3]])
        with self.assertRaises(TypeError):
            _run_b3("not-an-image")  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            _run_b3([[1.0, 2]])  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            _run_b3([[True, 0]])  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            _run_b3([[-1, 0]])
        with self.assertRaises(ValueError):
            _run_b3([[0, 256]])


class B3SchemaOrderingAliasingTests(unittest.TestCase):
    def test_returned_schema_dimensions_and_int_flags(self) -> None:
        image = [[1, 2, 3], [4, 5, 6]]
        result = _run_b3(image, bit_depth=4)
        self.assertEqual(
            list(result.keys()),
            ["configuration", "responses", "local_maxima", "methods", "matched_b2"],
        )
        self.assertEqual(
            list(result["configuration"].keys()),
            [
                "bit_depth",
                "j_max",
                "lambda_numerator",
                "lambda_denominator",
                "lambda",
                "weight_family",
                "weights",
                "coverage_numerator",
                "coverage_denominator",
                "coverage",
                "sign_policy",
                "fine_floor",
                "method_ids",
                "nearest_mechanism_precedence",
            ],
        )
        self.assertEqual(list(result["methods"].keys()), list(METHOD_IDS))
        self.assertEqual(result["configuration"]["method_ids"], list(METHOD_IDS))
        self.assertEqual(
            result["configuration"]["nearest_mechanism_precedence"], list(A5_PRECEDENCE)
        )
        self.assertEqual(sorted(result["responses"]), [1, 2])
        self.assertEqual(sorted(result["local_maxima"]), [1, 2])
        for j in (1, 2):
            self.assertEqual(list(result["local_maxima"][j].keys()), ["H", "V"])
            for orientation in ("H", "V"):
                self.assertEqual(
                    list(result["local_maxima"][j][orientation].keys()),
                    [
                        "threshold_pass",
                        "negative_neighbour_magnitude",
                        "positive_neighbour_magnitude",
                        "local_maximum",
                    ],
                )
        for method, node in result["methods"].items():
            with self.subTest(method=method):
                self.assertEqual(
                    list(node.keys()),
                    ["metadata", "scores", "orientation_marks", "final_mark"],
                )
                self.assertEqual(
                    list(node["metadata"].keys()),
                    [
                        "method_id",
                        "scales",
                        "score_definition",
                        "threshold",
                        "threshold_text",
                        "provenance_source_ids",
                        "provenance_citation_keys",
                        "reference_note",
                    ],
                )
                self.assertEqual(node["metadata"]["method_id"], method)
                self.assertEqual(list(node["scores"].keys()), ["H", "V", "combined"])
                self.assertEqual(list(node["orientation_marks"].keys()), ["H", "V"])
                for role in ("H", "V", "combined"):
                    grid = node["scores"][role]
                    self.assertEqual(len(grid), 2)
                    self.assertEqual(len(grid[0]), 3)
                    for row in grid:
                        for pair in row:
                            self.assertIs(type(pair), tuple)
                            self.assertEqual(len(pair), 2)
                            num, den = pair
                            self.assertIs(type(num), int)
                            self.assertIs(type(den), int)
                            self.assertGreater(den, 0)
                            self.assertEqual(math.gcd(num, den), 1)
                for orientation in ("H", "V"):
                    grid = node["orientation_marks"][orientation]
                    self.assertEqual(len(grid), 2)
                    self.assertEqual(len(grid[0]), 3)
                    for row in grid:
                        for value in row:
                            self.assertIs(type(value), int)
                            self.assertIn(value, (0, 1))
                for row in node["final_mark"]:
                    for value in row:
                        self.assertIs(type(value), int)
                        self.assertIn(value, (0, 1))
        self.assertEqual(
            list(result["matched_b2"].keys()),
            [
                "configuration",
                "responses",
                "per_scale",
                "scores",
                "fine_floor_pass",
                "orientation_marks",
                "g_t",
            ],
        )
        # Context-only descriptors never enter quantitative results.
        for name in ("SOBEL", "CANNY", "LOG"):
            self.assertNotIn(name, result["methods"])
            self.assertNotIn(name, result["configuration"]["nearest_mechanism_precedence"])

    def test_separate_roles_never_alias(self) -> None:
        image = [[3, 1, 4], [1, 5, 9]]
        result = _run_b3(image, bit_depth=4)
        roles: list[tuple[str, object]] = []
        for j in (1, 2):
            for orientation in ("H", "V"):
                for field, grid in result["local_maxima"][j][orientation].items():
                    roles.append(("local_maxima %d %s %s" % (j, orientation, field), grid))
        for method, node in result["methods"].items():
            for role in ("H", "V", "combined"):
                roles.append(("%s scores %s" % (method, role), node["scores"][role]))
            for orientation in ("H", "V"):
                roles.append(
                    ("%s marks %s" % (method, orientation), node["orientation_marks"][orientation])
                )
            roles.append(("%s final" % method, node["final_mark"]))
        for index in range(len(roles)):
            for other in range(index + 1, len(roles)):
                self.assertIsNot(
                    roles[index][1],
                    roles[other][1],
                    msg="aliased maps: %s vs %s" % (roles[index][0], roles[other][0]),
                )
        target = result["methods"]["WTMM_MAXIMA_LINE"]["final_mark"]
        before = [list(row) for row in result["methods"]["MATCHED_DISCRETE_MAXIMA_CHAIN"]["final_mark"]]
        original = target[0][0]
        target[0][0] = 1 - original
        try:
            self.assertEqual(
                result["methods"]["MATCHED_DISCRETE_MAXIMA_CHAIN"]["final_mark"], before
            )
        finally:
            target[0][0] = original

    def test_fresh_metadata_and_immutable_ids(self) -> None:
        self.assertIsInstance(b3.METHOD_IDS, tuple)
        self.assertEqual(tuple(b3.METHOD_IDS), METHOD_IDS)
        self.assertIsInstance(b3.NEAREST_MECHANISM_PRECEDENCE, tuple)
        self.assertEqual(tuple(b3.NEAREST_MECHANISM_PRECEDENCE), A5_PRECEDENCE)
        with self.assertRaises(TypeError):
            b3.METHOD_IDS[0] = "CHANGED"  # type: ignore[misc]
        with self.assertRaises(TypeError):
            b3.NEAREST_MECHANISM_PRECEDENCE[0] = "CHANGED"  # type: ignore[misc]
        first = b3.b3_metadata()
        second = b3.b3_metadata()
        self.assertEqual(first, second)
        self.assertIsNot(first, second)
        self.assertIsNot(first["methods"], second["methods"])
        first["methods"]["MULTISCALE_ENERGY"]["reference_note"] = "mutated"
        first["method_ids"].append("MUTATED")
        first["provenance"][0]["used_by"].append("MUTATED")
        first["traditional_context"]["SOBEL"]["status"] = "mutated"
        third = b3.b3_metadata()
        self.assertEqual(third, second)
        self.assertEqual(third["method_ids"], list(METHOD_IDS))
        image = [[1, 2], [3, 4]]
        one = _run_b3(image, bit_depth=3)
        two = _run_b3(image, bit_depth=3)
        one["methods"]["SINGLE_SCALE_HV_RESPONSE"]["metadata"]["threshold"] = (0, 1)
        one["configuration"]["weights"].append(99)
        self.assertNotEqual(
            one["methods"]["SINGLE_SCALE_HV_RESPONSE"]["metadata"]["threshold"],
            two["methods"]["SINGLE_SCALE_HV_RESPONSE"]["metadata"]["threshold"],
        )
        self.assertNotEqual(one["configuration"]["weights"], two["configuration"]["weights"])


class B3ProvenanceTests(unittest.TestCase):
    def test_every_identity_resolves_to_structured_register(self) -> None:
        register = _load_register()
        known = {
            str(entry["source_id"]): str(entry["citation_key"])
            for entry in register["sources"]
        }
        metadata = b3.b3_metadata()
        self.assertEqual(
            metadata["nearest_mechanism_precedence"], list(A5_PRECEDENCE)
        )
        self.assertEqual(
            metadata["precedence_principle"],
            "NEAREST_REGISTERED_MECHANISM_BY_PRECEDENCE_NOT_EASIEST_PERFORMANCE",
        )
        expected = {
            "SCALE_MULTIPLICATION": [
                ("zhang_bao_2002", "ZhangBao2002"),
                ("bao_zhang_wu_2005", "BaoZhangWu2005"),
            ],
            "CROSS_SCALE_CORRELATION": [
                ("xu_weaver_healy_lu_1994", "XuWeaverHealyLu1994"),
            ],
            "WTMM_MAXIMA_LINE": [
                ("mallat_hwang_1992", "MallatHwang1992"),
                ("mallat_zhong_1992", "MallatZhong1992"),
                ("ducottet_fournel_barat_2004", "DucottetFournelBarat2004"),
            ],
        }
        for method, pairs in expected.items():
            with self.subTest(method=method):
                node = metadata["methods"][method]
                self.assertEqual(
                    list(zip(node["provenance_source_ids"], node["provenance_citation_keys"])),
                    pairs,
                )
                for source_id, citation_key in pairs:
                    self.assertIn(source_id, known)
                    self.assertEqual(known[source_id], citation_key)
        # No unregistered alias appears anywhere in the metadata.
        for entry in metadata["provenance"]:
            with self.subTest(source=entry["source_id"]):
                self.assertIn(entry["source_id"], known)
                self.assertEqual(known[entry["source_id"]], entry["citation_key"])
        for method, node in metadata["methods"].items():
            for source_id in node["provenance_source_ids"]:
                self.assertIn(source_id, known)
            for citation_key in node["provenance_citation_keys"]:
                self.assertIn(citation_key, set(known.values()))
        # Result-level metadata carries the same registered identities.
        result = _run_b3([[1, 2], [3, 4]], bit_depth=3)
        for method, node in result["methods"].items():
            with self.subTest(method=method):
                for source_id in node["metadata"]["provenance_source_ids"]:
                    self.assertIn(source_id, known)

    def test_traditional_context_stays_context_only(self) -> None:
        metadata = b3.b3_metadata()
        context = metadata["traditional_context"]
        self.assertEqual(set(context), {"SOBEL", "CANNY", "LOG"})
        for name, entry in context.items():
            with self.subTest(name=name):
                self.assertEqual(entry["status"], "CONTEXT_ONLY_NOT_IMPLEMENTED_IN_B3")
                self.assertNotIn("source_id", entry)
                self.assertNotIn("citation_key", entry)


class B3ByteHygieneTests(unittest.TestCase):
    def test_source_and_test_bytes_are_utf8_lf_single_newline(self) -> None:
        for path in (SCRIPT_PATH, TEST_PATH):
            with self.subTest(path=str(path)):
                raw = path.read_bytes()
                self.assertFalse(
                    raw.startswith(b"\xef\xbb\xbf"), msg="BOM found in %s" % path
                )
                raw.decode("utf-8")
                self.assertNotIn(b"\r", raw, msg="CR byte found in %s" % path)
                self.assertTrue(raw.endswith(b"\n"), msg="missing final LF in %s" % path)
                self.assertFalse(
                    raw.endswith(b"\n\n"), msg="extra final newline in %s" % path
                )
                self.assertEqual(
                    len(raw) - len(raw.rstrip(b"\n")),
                    1,
                    msg="exactly one final newline required in %s" % path,
                )

    def test_no_stub_or_skip_markers(self) -> None:
        source = TEST_PATH.read_bytes().decode("utf-8")
        lowered = source.lower()
        # Split literals avoid self-matching the checked words.
        self.assertNotIn("place" + "holder", lowered.replace("test_no_stub_or_skip_markers", ""))
        self.assertNotIn("to" + "do", lowered)
        self.assertNotIn("skip" + "test", lowered)
        self.assertNotIn("@unittest." + "skip", lowered)
        self.assertNotIn("expected" + "failure", lowered)
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                name = ""
                if isinstance(func, ast.Attribute):
                    name = func.attr
                elif isinstance(func, ast.Name):
                    name = func.id
                self.assertNotIn(name, ("skip" + "Test", "skip", "expected" + "Failure"))


if __name__ == "__main__":
    unittest.main()
