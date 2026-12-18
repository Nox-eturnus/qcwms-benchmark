from __future__ import annotations

import json
import hashlib
import math
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER_PATH = ROOT / "artifacts" / "a2_predicate_fixtures.json"
SPEC_PATH = ROOT / "algorithm_spec.md"


def load_ledger() -> dict:
    return json.loads(LEDGER_PATH.read_text(encoding="utf-8"))


def reflect_index(q: int, length: int) -> int:
    if length < 1:
        raise ValueError("axis length must be positive")
    t = q % (2 * length)
    return t if t < length else 2 * length - 1 - t


def half_sum_width(j: int, b: int) -> int:
    if j < 1 or b < 1:
        raise ValueError("j and b must be positive")
    return b + 2 * j - 1


def signed_response_width(j: int, b: int) -> int:
    if j < 1 or b < 1:
        raise ValueError("j and b must be positive")
    return b + 2 * j


def magnitude_width(j: int, b: int) -> int:
    if j < 1 or b < 1:
        raise ValueError("j and b must be positive")
    return b + 2 * j - 1


def response_trace(image: list[list[int]], j: int, orientation: str, r: int, c: int) -> dict:
    height, width = len(image), len(image[0])
    h = 1 << (j - 1)
    rows = list(range(-h, h))
    cols = list(range(-h, h))
    if orientation == "H":
        negative = [(r + dr, c + dc) for dr in rows for dc in range(-h, 0)]
        positive = [(r + dr, c + dc) for dr in rows for dc in range(0, h)]
    elif orientation == "V":
        negative = [(r + dr, c + dc) for dr in range(-h, 0) for dc in cols]
        positive = [(r + dr, c + dc) for dr in range(0, h) for dc in cols]
    else:
        raise ValueError("orientation must be H or V")

    def reflected_value(raw: tuple[int, int]) -> int:
        rr, cc = raw
        return image[reflect_index(rr, height)][reflect_index(cc, width)]

    negative_sum = sum(reflected_value(raw) for raw in negative)
    positive_sum = sum(reflected_value(raw) for raw in positive)
    signed = negative_sum - positive_sum
    return {
        "negative_raw": [list(raw) for raw in negative],
        "positive_raw": [list(raw) for raw in positive],
        "negative_sum": negative_sum,
        "positive_sum": positive_sum,
        "signed_response": signed,
        "magnitude": abs(signed),
    }


def threshold_value(j: int, b: int, numerator: int, denominator: int) -> int:
    if not (0 < numerator <= denominator) or math.gcd(numerator, denominator) != 1:
        raise ValueError("threshold fraction must be positive, <= 1, and reduced")
    n_half = 1 << (2 * j - 1)
    product = numerator * n_half * ((1 << b) - 1)
    return (product + denominator - 1) // denominator


def delta(orientation: str) -> tuple[int, int]:
    if orientation == "H":
        return 0, 1
    if orientation == "V":
        return 1, 0
    raise ValueError("orientation must be H or V")


def local_max_trace(image, j, orientation, r, c, b, numerator, denominator) -> dict:
    dr, dc = delta(orientation)
    center = response_trace(image, j, orientation, r, c)
    negative = response_trace(image, j, orientation, r - dr, c - dc)
    positive = response_trace(image, j, orientation, r + dr, c + dc)
    tau = threshold_value(j, b, numerator, denominator)
    is_maximum = (
        center["magnitude"] >= tau
        and center["magnitude"] >= negative["magnitude"]
        and center["magnitude"] > positive["magnitude"]
    )
    return {
        "tau": tau,
        "center": center,
        "negative_neighbour_magnitude": negative["magnitude"],
        "positive_neighbour_magnitude": positive["magnitude"],
        "maximum": int(is_maximum),
    }


def score_trace(image, coordinate, config, orientation):
    r, c = coordinate
    signed_scale_one = response_trace(image, 1, orientation, r, c)["signed_response"]
    contributions = []
    for j, weight in enumerate(config["weights"], start=1):
        trace = local_max_trace(
            image, j, orientation, r, c, config["b"],
            config["lambda_numerator"], config["lambda_denominator"],
        )
        signed = trace["center"]["signed_response"]
        consistent = (
            config["sign_policy"] == "OFF"
            or (signed != 0 and signed_scale_one != 0 and (signed > 0) == (signed_scale_one > 0))
        )
        contributions.append(weight * trace["maximum"] * int(consistent))
    score = sum(contributions)
    floor_pass = (
        config["fine_floor"] == "OFF"
        or abs(signed_scale_one) >= threshold_value(
            1, config["b"], config["lambda_numerator"], config["lambda_denominator"]
        )
    )
    return {"contributions": contributions, "score": score,
            "floor_pass": int(floor_pass),
            "orientation_mark": int(score >= config["l_min"] and floor_pass)}


def fixture_by_id(fixture_id: str) -> dict:
    fixtures = load_ledger()["fixtures"]
    records = fixtures["eight_by_eight"] + fixtures["sixteen_by_sixteen"]
    matches = [record for record in records if record["fixture_id"] == fixture_id]
    if len(matches) != 1:
        raise AssertionError(f"expected one fixture {fixture_id}, found {len(matches)}")
    return matches[0]


PREDICATE_8X8_FIXTURE_IDS = (
    "F8_VERTICAL_STEP",
    "F8_HORIZONTAL_STEP",
    "F8_H_TIE",
    "F8_V_TIE",
)
TRACE_EVIDENCE_FIELDS = (
    "negative_reflected",
    "positive_reflected",
    "negative_values",
    "positive_values",
)


def iter_predicate_8x8_trace_dicts():
    """Yield every central and neighbour response trace in the four predicates."""
    for fixture_id in PREDICATE_8X8_FIXTURE_IDS:
        fixture = fixture_by_id(fixture_id)
        for point in fixture["points"]:
            coordinate = tuple(point["coordinate"])
            for scale_key, orientations in point["scales"].items():
                for orientation, central in orientations.items():
                    prefix = f"{fixture_id} {coordinate} j={scale_key} {orientation}"
                    yield prefix + " center", fixture["image"], central
                    yield prefix + " negative", fixture["image"], central["negative"]
                    yield prefix + " positive", fixture["image"], central["positive"]


class A2LedgerContractTests(unittest.TestCase):
    def test_ledger_exists_and_has_frozen_top_level_contract(self) -> None:
        payload = load_ledger()
        self.assertEqual(payload["schema_version"], "A2_FIXTURES_V1")
        self.assertEqual(payload["phase"], "A2")
        self.assertEqual(payload["status"], "FROZEN")
        self.assertEqual(payload["normative_spec"], "algorithm_spec.md")
        self.assertEqual(payload["integer_encoding"], "JSON integers and reduced rational text; no floats")
        self.assertEqual(set(payload["fixtures"]), {"eight_by_eight", "sixteen_by_sixteen"})

    def test_reflection_formula_handles_edges_periods_and_length_one(self) -> None:
        self.assertEqual([reflect_index(q, 4) for q in range(-6, 10)],
                         [2, 3, 3, 2, 1, 0, 0, 1, 2, 3, 3, 2, 1, 0, 0, 1])
        self.assertEqual([reflect_index(q, 1) for q in range(-4, 5)], [0] * 9)
        with self.assertRaisesRegex(ValueError, "positive"):
            reflect_index(0, 0)

    def test_width_formulas_cover_exact_extrema(self) -> None:
        for b in (1, 8, 12, 16):
            for j in (1, 2, 3, 4):
                n_half = 1 << (2 * j - 1)
                maximum = n_half * ((1 << b) - 1)
                self.assertLess(maximum, 1 << half_sum_width(j, b))
                signed_width = signed_response_width(j, b)
                self.assertGreaterEqual(maximum, 0)
                self.assertGreaterEqual(-maximum, -(1 << (signed_width - 1)))
                self.assertLessEqual(maximum, (1 << (signed_width - 1)) - 1)
                self.assertLess(maximum, 1 << magnitude_width(j, b))


class A2EightByEightFixtureTests(unittest.TestCase):
    def test_all_predicate_trace_dicts_have_required_reflection_and_value_fields(self) -> None:
        trace_records = list(iter_predicate_8x8_trace_dicts())
        self.assertEqual(len(trace_records), 48)
        missing = []
        for label, _image, trace in trace_records:
            absent = [field for field in TRACE_EVIDENCE_FIELDS if field not in trace]
            if absent:
                missing.append((label, absent))
        self.assertEqual(
            missing,
            [],
            msg=(
                f"{len(missing)} of the 48 8x8 central/neighbor traces lack "
                f"required evidence fields: {missing}"
            ),
        )

    def _assert_trace_evidence_is_independently_recomputed(
        self, image: list[list[int]], trace: dict, label: str
    ) -> None:
        for field in TRACE_EVIDENCE_FIELDS:
            self.assertIn(field, trace, msg=f"{label} missing {field}")
        height, width = len(image), len(image[0])
        for raw_field, reflected_field, values_field in (
            ("negative_raw", "negative_reflected", "negative_values"),
            ("positive_raw", "positive_reflected", "positive_values"),
        ):
            raw = trace[raw_field]
            expected_reflected = [
                [reflect_index(rr, height), reflect_index(cc, width)]
                for rr, cc in raw
            ]
            expected_values = [
                image[rr][cc] for rr, cc in expected_reflected
            ]
            self.assertEqual(
                trace[reflected_field],
                expected_reflected,
                msg=f"{label} {reflected_field} is not reflect_L(raw)",
            )
            self.assertEqual(
                trace[values_field],
                expected_values,
                msg=f"{label} {values_field} is not sampled from image",
            )
            self.assertEqual(
                len(trace[reflected_field]),
                len(raw),
                msg=f"{label} reflected multiplicity/length changed",
            )
            self.assertEqual(
                len(trace[values_field]),
                len(raw),
                msg=f"{label} sampled-value multiplicity/length changed",
            )
            self.assertEqual(
                trace["negative_sum"] if raw_field == "negative_raw" else trace["positive_sum"],
                sum(trace[values_field]),
                msg=f"{label} sum disagrees with independently sampled values",
            )
        self.assertEqual(
            trace["signed_response"],
            trace["negative_sum"] - trace["positive_sum"],
            msg=f"{label} signed response arithmetic mismatch",
        )
        self.assertEqual(
            trace["magnitude"],
            abs(trace["signed_response"]),
            msg=f"{label} magnitude arithmetic mismatch",
        )

    def test_all_predicate_trace_evidence_recomputes_from_reflection_and_image(self) -> None:
        for label, image, trace in iter_predicate_8x8_trace_dicts():
            self._assert_trace_evidence_is_independently_recomputed(image, trace, label)

    def test_vertical_step_fixture_has_exact_configuration_and_mark(self) -> None:
        step = fixture_by_id("F8_VERTICAL_STEP")
        self.assertEqual(step["config"]["lambda"], "1/8")
        self.assertEqual(step["config"]["weights"], [1, 1])
        self.assertEqual(step["config"]["coverage"], "1")
        self.assertEqual(step["config"]["l_min"], 2)
        self.assertEqual(step["config"]["sign_policy"], "ANCHOR_FINE")
        self.assertEqual(step["points"][0]["coordinate"], [4, 4])
        self.assertEqual(step["points"][0]["scales"]["1"]["H"]["signed_response"], -128)
        self.assertEqual(step["points"][0]["scales"]["2"]["H"]["signed_response"], -512)
        self.assertEqual(step["points"][0]["l_h"], 2)
        self.assertEqual(step["points"][0]["l_v"], 0)
        self.assertEqual(step["points"][0]["g_t"], 1)

    def test_tie_fixture_has_positive_endpoint_rule(self) -> None:
        tie = fixture_by_id("F8_H_TIE")
        row = [0, 0, 0, 64, 0, 0, 0, 0]
        self.assertEqual(tie["image"], [row] * 8)
        points = {tuple(point["coordinate"]): point for point in tie["points"]}
        self.assertIn((4, 3), points)
        self.assertIn((4, 4), points)
        self.assertEqual(points[(4, 3)]["scales"]["1"]["H"]["magnitude"], 128)
        self.assertEqual(points[(4, 4)]["scales"]["1"]["H"]["magnitude"], 128)
        self.assertEqual(points[(4, 3)]["scales"]["1"]["H"]["maximum"], 0)
        self.assertEqual(points[(4, 4)]["scales"]["1"]["H"]["maximum"], 1)

    def test_every_stored_scale_orientation_recomputes_from_independent_helpers(self) -> None:
        response_fields = (
            "negative_raw",
            "positive_raw",
            "negative_sum",
            "positive_sum",
            "signed_response",
            "magnitude",
        )
        for fixture_id in (
            "F8_VERTICAL_STEP",
            "F8_HORIZONTAL_STEP",
            "F8_H_TIE",
            "F8_V_TIE",
        ):
            fixture = fixture_by_id(fixture_id)
            image = fixture["image"]
            config = fixture["config"]
            for point in fixture["points"]:
                r, c = point["coordinate"]
                signed_scale_one = {}
                for orientation in ("H", "V"):
                    signed_scale_one[orientation] = response_trace(
                        image, 1, orientation, r, c
                    )["signed_response"]
                for scale_key, orientations in point["scales"].items():
                    j = int(scale_key)
                    for orientation, stored in orientations.items():
                        expected = local_max_trace(
                            image,
                            j,
                            orientation,
                            r,
                            c,
                            config["b"],
                            config["lambda_numerator"],
                            config["lambda_denominator"],
                        )
                        for field in response_fields:
                            self.assertEqual(
                                stored[field],
                                expected["center"][field],
                                msg=f"{fixture_id} {point['coordinate']} j={j} {orientation} {field}",
                            )
                        self.assertEqual(stored["tau"], expected["tau"])
                        self.assertEqual(
                            stored["negative_neighbour_magnitude"],
                            expected["negative_neighbour_magnitude"],
                        )
                        self.assertEqual(
                            stored["positive_neighbour_magnitude"],
                            expected["positive_neighbour_magnitude"],
                        )
                        self.assertEqual(stored["maximum"], expected["maximum"])
                        dr, dc = delta(orientation)
                        negative = response_trace(image, j, orientation, r - dr, c - dc)
                        positive = response_trace(image, j, orientation, r + dr, c + dc)
                        for neighbour_name, expected_neighbour in (
                            ("negative", negative),
                            ("positive", positive),
                        ):
                            for field in response_fields:
                                self.assertEqual(
                                    stored[neighbour_name][field],
                                    expected_neighbour[field],
                                    msg=f"{fixture_id} {point['coordinate']} j={j} "
                                        f"{orientation} {neighbour_name} {field}",
                                )
                        consistent = (
                            config["sign_policy"] == "OFF"
                            or (
                                stored["signed_response"] != 0
                                and signed_scale_one[orientation] != 0
                                and (stored["signed_response"] > 0)
                                == (signed_scale_one[orientation] > 0)
                            )
                        )
                        self.assertEqual(stored["sign_consistent"], int(consistent))

    def test_h_v_fixture_pairs_are_transpose_symmetric(self) -> None:
        pairs = (
            ("F8_VERTICAL_STEP", "F8_HORIZONTAL_STEP"),
            ("F8_H_TIE", "F8_V_TIE"),
        )
        for source_id, transpose_id in pairs:
            source = fixture_by_id(source_id)
            transposed = fixture_by_id(transpose_id)
            source_image = source["image"]
            transpose_image = [list(row) for row in zip(*source_image)]
            self.assertEqual(transpose_image, transposed["image"])
            target_points = {
                tuple(point["coordinate"]): point for point in transposed["points"]
            }
            for source_point in source["points"]:
                r, c = source_point["coordinate"]
                target_point = target_points[(c, r)]
                for scale_key in source_point["scales"]:
                    j = int(scale_key)
                    source_trace = local_max_trace(
                        source_image,
                        j,
                        "H",
                        r,
                        c,
                        source["config"]["b"],
                        source["config"]["lambda_numerator"],
                        source["config"]["lambda_denominator"],
                    )
                    target_trace = local_max_trace(
                        transpose_image,
                        j,
                        "V",
                        c,
                        r,
                        transposed["config"]["b"],
                        transposed["config"]["lambda_numerator"],
                        transposed["config"]["lambda_denominator"],
                    )
                    self.assertEqual(
                        source_trace["center"]["signed_response"],
                        target_trace["center"]["signed_response"],
                    )
                    self.assertEqual(
                        source_trace["center"]["magnitude"],
                        target_trace["center"]["magnitude"],
                    )
                    self.assertEqual(source_trace["tau"], target_trace["tau"])
                    self.assertEqual(source_trace["maximum"], target_trace["maximum"])
                    self.assertEqual(
                        source_point["scales"][scale_key]["H"]["signed_response"],
                        target_point["scales"][scale_key]["V"]["signed_response"],
                    )


class A2SixteenBySixteenFixtureTests(unittest.TestCase):
    _RESPONSE_FIELDS = (
        "negative_raw",
        "positive_raw",
        "negative_sum",
        "positive_sum",
        "signed_response",
        "magnitude",
    )

    @staticmethod
    def _shift_raw(raw: list[list[int]], dr: int, dc: int) -> list[list[int]]:
        return [[r + dr, c + dc] for r, c in raw]

    def _assert_stored_response_matches(self, image, stored, expected) -> None:
        for field in self._RESPONSE_FIELDS:
            self.assertEqual(stored[field], expected[field])
        height, width = len(image), len(image[0])
        for raw_field, reflected_field, values_field in (
            ("negative_raw", "negative_reflected", "negative_values"),
            ("positive_raw", "positive_reflected", "positive_values"),
        ):
            reflected = [
                [reflect_index(rr, height), reflect_index(cc, width)]
                for rr, cc in stored[raw_field]
            ]
            values = [image[rr][cc] for rr, cc in reflected]
            self.assertEqual(stored[reflected_field], reflected)
            self.assertEqual(stored[values_field], values)

    def _assert_stored_local_trace_matches(self, fixture, coordinate, j, orientation, stored):
        image = fixture["image"]
        config = fixture["config"]
        r, c = coordinate
        expected = local_max_trace(
            image,
            j,
            orientation,
            r,
            c,
            config["b"],
            config["lambda_numerator"],
            config["lambda_denominator"],
        )
        stored_center = stored["center"] if "center" in stored else stored
        self._assert_stored_response_matches(image, stored_center, expected["center"])
        dr, dc = delta(orientation)
        expected_negative = response_trace(image, j, orientation, r - dr, c - dc)
        expected_positive = response_trace(image, j, orientation, r + dr, c + dc)
        self._assert_stored_response_matches(image, stored["negative"], expected_negative)
        self._assert_stored_response_matches(image, stored["positive"], expected_positive)
        self.assertEqual(stored["tau"], expected["tau"])
        self.assertEqual(
            stored["negative_neighbour_magnitude"],
            expected_negative["magnitude"],
        )
        self.assertEqual(
            stored["positive_neighbour_magnitude"],
            expected_positive["magnitude"],
        )
        self.assertEqual(stored["maximum"], expected["maximum"])
        signed_scale_one = response_trace(image, 1, orientation, r, c)["signed_response"]
        signed = expected["center"]["signed_response"]
        consistent = (
            config["sign_policy"] == "OFF"
            or (
                signed != 0
                and signed_scale_one != 0
                and (signed > 0) == (signed_scale_one > 0)
            )
        )
        self.assertEqual(stored["sign_consistent"], int(consistent))
        return expected

    def _assert_representative_matches_point(self, fixture, record, coordinate) -> None:
        self.assertEqual(tuple(record["coordinate"]), coordinate)
        self.assertEqual(record["parameters"], fixture["config"])
        expected_scores = {
            orientation: score_trace(fixture["image"], coordinate, fixture["config"], orientation)
            for orientation in ("H", "V")
        }
        self.assertEqual(record["scores"], expected_scores)
        self.assertEqual(record["l_h"], expected_scores["H"]["score"])
        self.assertEqual(record["l_v"], expected_scores["V"]["score"])
        self.assertEqual(
            record["orientation_marks"],
            {
                orientation: expected_scores[orientation]["orientation_mark"]
                for orientation in ("H", "V")
            },
        )
        self.assertEqual(
            record["g_t"],
            int(record["orientation_marks"]["H"] or record["orientation_marks"]["V"]),
        )
        for j in (1, 2, 3):
            for orientation in ("H", "V"):
                self._assert_stored_local_trace_matches(
                    fixture,
                    coordinate,
                    j,
                    orientation,
                    record["scales"][str(j)][orientation],
                )
                stored_center = record["scales"][str(j)][orientation]
                self.assertEqual(
                    record["image_values"][orientation][str(j)]["negative"],
                    stored_center["negative_values"],
                )
                self.assertEqual(
                    record["image_values"][orientation][str(j)]["positive"],
                    stored_center["positive_values"],
                )

    def test_paired_records_have_exact_masks_and_configuration(self) -> None:
        base = fixture_by_id("F16_RECTANGLE_BASE")
        translated = fixture_by_id("F16_RECTANGLE_TRANSLATED")
        self.assertEqual(base["translation"], [1, 2])
        self.assertEqual(base["mask"]["rows"], [5, 6, 7, 8, 9, 10])
        self.assertEqual(base["mask"]["columns"], [5, 6, 7, 8, 9])
        self.assertEqual(translated["mask"]["rows"], [6, 7, 8, 9, 10, 11])
        self.assertEqual(translated["mask"]["columns"], [7, 8, 9, 10, 11])
        self.assertEqual(base["translation"], translated["translation"])
        self.assertEqual(base["H"], 16)
        self.assertEqual(base["W"], 16)
        self.assertEqual(base["b"], 8)
        expected_config = {
            "b": 8,
            "coverage": "1/2",
            "fine_floor": "ON_AT_PRIMARY_THRESHOLD",
            "j": 3,
            "l_min": 2,
            "lambda": "1/16",
            "lambda_denominator": 16,
            "lambda_numerator": 1,
            "sign_policy": "ANCHOR_FINE",
            "weight_family": "UNIFORM",
            "weights": [1, 1, 1],
        }
        self.assertEqual(base["config"], expected_config)
        self.assertEqual(translated["config"], expected_config)
        for fixture, rows, columns in (
            (base, [5, 6, 7, 8, 9, 10], [5, 6, 7, 8, 9]),
            (translated, [6, 7, 8, 9, 10, 11], [7, 8, 9, 10, 11]),
        ):
            expected_coordinates = [(r, c) for r in rows for c in columns]
            self.assertEqual(len(fixture["points"]), 30)
            self.assertEqual(
                [tuple(point["coordinate"]) for point in fixture["points"]],
                expected_coordinates,
            )
        self.assertEqual(
            [threshold_value(j, 8, 1, 16) for j in (1, 2, 3)],
            [32, 128, 510],
        )

    def test_translated_boundary_checks_survive_sorted_key_round_trip(self) -> None:
        records = load_ledger()["fixtures"]["sixteen_by_sixteen"]
        translated_matches = [
            record
            for record in records
            if record.get("fixture_id") == "F16_RECTANGLE_TRANSLATED"
        ]
        self.assertEqual(len(translated_matches), 1)
        translated = translated_matches[0]
        self.assertIn("boundary_checks", translated)
        self.assertEqual(len(translated["boundary_checks"]), 4)
        expected_boundary_keys = {
            ((0, 0), "H"),
            ((0, 0), "V"),
            ((15, 15), "H"),
            ((15, 15), "V"),
        }
        actual_boundary_keys = {
            (tuple(record["coordinate"]), record["orientation"])
            for record in translated["boundary_checks"]
        }
        self.assertEqual(actual_boundary_keys, expected_boundary_keys)

        round_tripped = json.loads(json.dumps(translated, sort_keys=True))
        self.assertIn("boundary_checks", round_tripped)
        self.assertEqual(len(round_tripped["boundary_checks"]), 4)
        self.assertEqual(
            {
                (tuple(record["coordinate"]), record["orientation"])
                for record in round_tripped["boundary_checks"]
            },
            expected_boundary_keys,
        )

    def test_every_mask_trace_recomputes_and_translates_without_reflection(self) -> None:
        base = fixture_by_id("F16_RECTANGLE_BASE")
        translated = fixture_by_id("F16_RECTANGLE_TRANSLATED")
        base_points = {tuple(point["coordinate"]): point for point in base["points"]}
        translated_points = {
            tuple(point["coordinate"]): point for point in translated["points"]
        }
        self.assertEqual(len(base_points), 30)
        self.assertEqual(len(translated_points), 30)

        for (r, c), base_point in base_points.items():
            target_coordinate = (r + 1, c + 2)
            self.assertIn(target_coordinate, translated_points)
            translated_point = translated_points[target_coordinate]
            for orientation in ("H", "V"):
                base_score = score_trace(base["image"], (r, c), base["config"], orientation)
                translated_score = score_trace(
                    translated["image"], target_coordinate, translated["config"], orientation
                )
                self.assertEqual(base_score, translated_score)
                stored_score = base_point["scores"][orientation]
                self.assertEqual(stored_score, base_score)
                self.assertEqual(
                    translated_point["scores"][orientation], translated_score
                )

                for j in (1, 2, 3):
                    base_trace = base_point["scales"][str(j)][orientation]
                    translated_trace = translated_point["scales"][str(j)][orientation]
                    expected = local_max_trace(
                        base["image"],
                        j,
                        orientation,
                        r,
                        c,
                        base["config"]["b"],
                        base["config"]["lambda_numerator"],
                        base["config"]["lambda_denominator"],
                    )
                    translated_expected = local_max_trace(
                        translated["image"],
                        j,
                        orientation,
                        *target_coordinate,
                        translated["config"]["b"],
                        translated["config"]["lambda_numerator"],
                        translated["config"]["lambda_denominator"],
                    )
                    self._assert_stored_response_matches(
                        base["image"], base_trace, expected["center"]
                    )
                    self._assert_stored_response_matches(
                        translated["image"], translated_trace, translated_expected["center"]
                    )
                    for field in self._RESPONSE_FIELDS:
                        self.assertEqual(base_trace[field], expected["center"][field])
                        self.assertEqual(
                            translated_trace[field], translated_expected["center"][field]
                        )
                        self.assertEqual(
                            translated_trace[field], self._shift_raw(base_trace[field], 1, 2)
                            if field.endswith("_raw")
                            else base_trace[field],
                        )
                    self.assertEqual(base_trace["tau"], expected["tau"])
                    self.assertEqual(translated_trace["tau"], translated_expected["tau"])
                    self.assertEqual(base_trace["maximum"], expected["maximum"])
                    self.assertEqual(
                        translated_trace["maximum"], translated_expected["maximum"]
                    )
                    dr, dc = delta(orientation)
                    expected_neighbours = (
                        ("negative", response_trace(base["image"], j, orientation, r - dr, c - dc),
                         response_trace(translated["image"], j, orientation,
                                        target_coordinate[0] - dr, target_coordinate[1] - dc)),
                        ("positive", response_trace(base["image"], j, orientation, r + dr, c + dc),
                         response_trace(translated["image"], j, orientation,
                                        target_coordinate[0] + dr, target_coordinate[1] + dc)),
                    )
                    for neighbour_name, expected_neighbour, translated_neighbour in expected_neighbours:
                        self._assert_stored_response_matches(
                            base["image"], base_trace[neighbour_name], expected_neighbour
                        )
                        self._assert_stored_response_matches(
                            translated["image"],
                            translated_trace[neighbour_name],
                            translated_neighbour,
                        )
                        for field in self._RESPONSE_FIELDS:
                            self.assertEqual(
                                base_trace[neighbour_name][field], expected_neighbour[field]
                            )
                            self.assertEqual(
                                translated_trace[neighbour_name][field],
                                translated_neighbour[field],
                            )
                            if field.endswith("_raw"):
                                self.assertEqual(
                                    translated_trace[neighbour_name][field],
                                    self._shift_raw(base_trace[neighbour_name][field], 1, 2),
                                )
                            else:
                                self.assertEqual(
                                    translated_trace[neighbour_name][field],
                                    base_trace[neighbour_name][field],
                                )
                    self.assertEqual(
                        base_trace["negative_neighbour_magnitude"],
                        expected["negative_neighbour_magnitude"],
                    )
                    self.assertEqual(
                        base_trace["positive_neighbour_magnitude"],
                        expected["positive_neighbour_magnitude"],
                    )
                    self.assertEqual(
                        translated_trace["negative_neighbour_magnitude"],
                        translated_expected["negative_neighbour_magnitude"],
                    )
                    self.assertEqual(
                        translated_trace["positive_neighbour_magnitude"],
                        translated_expected["positive_neighbour_magnitude"],
                    )
                    self.assertEqual(
                        translated_trace["negative_neighbour_magnitude"],
                        base_trace["negative_neighbour_magnitude"],
                    )
                    self.assertEqual(
                        translated_trace["positive_neighbour_magnitude"],
                        base_trace["positive_neighbour_magnitude"],
                    )
                    self.assertEqual(
                        translated_trace["sign_consistent"], base_trace["sign_consistent"]
                    )
                    signed_scale_one = response_trace(
                        base["image"], 1, orientation, r, c
                    )["signed_response"]
                    signed = expected["center"]["signed_response"]
                    expected_consistent = (
                        base["config"]["sign_policy"] == "OFF"
                        or (
                            signed != 0
                            and signed_scale_one != 0
                            and (signed > 0) == (signed_scale_one > 0)
                        )
                    )
                    self.assertEqual(base_trace["sign_consistent"], int(expected_consistent))
                    translated_signed_scale_one = response_trace(
                        translated["image"], 1, orientation, *target_coordinate
                    )["signed_response"]
                    translated_signed = translated_expected["center"]["signed_response"]
                    translated_expected_consistent = (
                        translated["config"]["sign_policy"] == "OFF"
                        or (
                            translated_signed != 0
                            and translated_signed_scale_one != 0
                            and (translated_signed > 0)
                            == (translated_signed_scale_one > 0)
                        )
                    )
                    self.assertEqual(
                        translated_trace["sign_consistent"],
                        int(translated_expected_consistent),
                    )

            self.assertEqual(base_point["l_h"], base_point["scores"]["H"]["score"])
            self.assertEqual(base_point["l_v"], base_point["scores"]["V"]["score"])
            self.assertEqual(
                translated_point["l_h"], translated_point["scores"]["H"]["score"]
            )
            self.assertEqual(
                translated_point["l_v"], translated_point["scores"]["V"]["score"]
            )
            self.assertEqual(
                base_point["orientation_marks"],
                {
                    "H": base_point["scores"]["H"]["orientation_mark"],
                    "V": base_point["scores"]["V"]["orientation_mark"],
                },
            )
            self.assertEqual(
                translated_point["orientation_marks"],
                {
                    "H": translated_point["scores"]["H"]["orientation_mark"],
                    "V": translated_point["scores"]["V"]["orientation_mark"],
                },
            )
            self.assertEqual(
                base_point["g_t"],
                int(base_point["orientation_marks"]["H"] or base_point["orientation_marks"]["V"]),
            )
            self.assertEqual(
                translated_point["g_t"],
                int(
                    translated_point["orientation_marks"]["H"]
                    or translated_point["orientation_marks"]["V"]
                ),
            )
            self.assertEqual(base_point["g_t"], translated_point["g_t"])

    def test_j3_mask_supports_are_raw_interior_for_both_pairs(self) -> None:
        base = fixture_by_id("F16_RECTANGLE_BASE")
        translated = fixture_by_id("F16_RECTANGLE_TRANSLATED")
        for fixture in (base, translated):
            for point in fixture["points"]:
                for orientation in ("H", "V"):
                    for name in ("", "negative", "positive"):
                        trace = point["scales"]["3"][orientation]
                        selected = trace if not name else trace[name]
                        for raw_field in ("negative_raw", "positive_raw"):
                            for rr, cc in selected[raw_field]:
                                self.assertGreaterEqual(rr, 0)
                                self.assertLess(rr, 16)
                                self.assertGreaterEqual(cc, 0)
                                self.assertLess(cc, 16)

    def test_representative_derivations_and_boundary_checks_are_separate(self) -> None:
        base = fixture_by_id("F16_RECTANGLE_BASE")
        translated = fixture_by_id("F16_RECTANGLE_TRANSLATED")
        expected_base = {(7, 6), (7, 9), (6, 7), (10, 7)}
        expected_translated = {(8, 8), (8, 11), (7, 9), (11, 9)}
        base_derivations = {
            tuple(record["coordinate"]): record
            for record in base["representative_derivations"]
        }
        translated_derivations = {
            tuple(record["coordinate"]): record
            for record in translated["representative_derivations"]
        }
        self.assertEqual(set(base_derivations), expected_base)
        self.assertEqual(set(translated_derivations), expected_translated)
        for coordinate, record in base_derivations.items():
            self._assert_representative_matches_point(base, record, coordinate)
        for coordinate, record in translated_derivations.items():
            self._assert_representative_matches_point(translated, record, coordinate)
        for record in (*base["representative_derivations"], *translated["representative_derivations"]):
            self.assertEqual(set(record["scales"]), {"1", "2", "3"})
            self.assertEqual(set(record["scores"]), {"H", "V"})
        expected_boundary_keys = {
            ((0, 0), "H"),
            ((0, 0), "V"),
            ((15, 15), "H"),
            ((15, 15), "V"),
        }
        for fixture in (base, translated):
            self.assertIn("boundary_checks", fixture)
            self.assertEqual(len(fixture["boundary_checks"]), 4)
            self.assertEqual(
                {
                    (tuple(record["coordinate"]), record["orientation"])
                    for record in fixture["boundary_checks"]
                },
                expected_boundary_keys,
            )
            mask_points = {
                (r, c)
                for r in fixture["mask"]["rows"]
                for c in fixture["mask"]["columns"]
            }
            for record in fixture["boundary_checks"]:
                self.assertNotIn(tuple(record["coordinate"]), mask_points)
                self.assertTrue(record["uses_reflection"])
                expected = local_max_trace(
                    fixture["image"],
                    3,
                    record["orientation"],
                    *record["coordinate"],
                    fixture["config"]["b"],
                    fixture["config"]["lambda_numerator"],
                    fixture["config"]["lambda_denominator"],
                )
                stored = record["trace"]
                for field in self._RESPONSE_FIELDS:
                    self.assertEqual(stored["center"][field], expected["center"][field])
                self.assertEqual(stored["tau"], expected["tau"])
                self.assertEqual(
                    stored["negative_neighbour_magnitude"],
                    expected["negative_neighbour_magnitude"],
                )
                self.assertEqual(
                    stored["positive_neighbour_magnitude"],
                    expected["positive_neighbour_magnitude"],
                )
                self.assertEqual(stored["maximum"], expected["maximum"])
                dr, dc = delta(record["orientation"])
                expected_negative = response_trace(
                    fixture["image"],
                    3,
                    record["orientation"],
                    record["coordinate"][0] - dr,
                    record["coordinate"][1] - dc,
                )
                expected_positive = response_trace(
                    fixture["image"],
                    3,
                    record["orientation"],
                    record["coordinate"][0] + dr,
                    record["coordinate"][1] + dc,
                )
                self._assert_stored_response_matches(
                    fixture["image"], stored["negative"], expected_negative
                )
                self._assert_stored_response_matches(
                    fixture["image"], stored["positive"], expected_positive
                )
                for raw_field, reflected_field in (
                    ("negative_raw", "negative_reflected"),
                    ("positive_raw", "positive_reflected"),
                ):
                    expected_reflected = [
                        [
                            reflect_index(rr, 16),
                            reflect_index(cc, 16),
                        ]
                        for rr, cc in stored["center"][raw_field]
                    ]
                    self.assertEqual(stored["center"][reflected_field], expected_reflected)
                    self.assertTrue(
                        any(raw != reflected for raw, reflected in zip(
                            stored["center"][raw_field], expected_reflected
                        ))
                    )

    def test_all_stored_numbers_are_integers_and_registered_rationals_are_reduced(self) -> None:
        payload = load_ledger()

        def visit(value):
            if isinstance(value, dict):
                for child in value.values():
                    visit(child)
            elif isinstance(value, list):
                for child in value:
                    visit(child)
            elif isinstance(value, float):
                self.fail(f"floating-point value found: {value!r}")
            elif isinstance(value, str) and "/" in value:
                numerator, denominator = value.split("/", 1)
                if numerator.isdigit() and denominator.isdigit():
                    n, d = int(numerator), int(denominator)
                    self.assertGreater(d, 0)
                    self.assertEqual(math.gcd(n, d), 1)

        visit(payload)


REQUIRED_HEADINGS = (
    "## Freeze metadata and authority",
    "## Mathematical domain and invalid addresses",
    "## Exact H/V support coordinates",
    "## Reflection and boundary convention",
    "## Arithmetic widths",
    "## Undecimated lattice and translation rule",
    "## Scale-normalized threshold",
    "## Local maximum, displacement, and tie rule",
    "## Sign consistency, scores, and hard mark",
    "## Frozen A7 candidate grid",
    "## Input, output, and work registers",
    "## Retrieval tasks",
    "## Input models",
    "## Classical comparator models",
    "## Asymptotic image families",
    "## Hand-worked 8x8 fixtures",
    "## Hand-worked 16x16 fixtures",
    "## Downstream invariants and forbidden reinterpretations",
    "## Validation and freeze gate",
)


def extract_markdown_section(markdown: str, heading: str) -> str:
    """Return an exact heading and its body through the next equal-level heading."""
    lines = markdown.splitlines(keepends=True)
    try:
        start = next(i for i, line in enumerate(lines) if line.rstrip("\r\n") == heading)
    except StopIteration as exc:
        raise AssertionError(f"missing exact heading: {heading}") from exc
    level = len(heading) - len(heading.lstrip("#"))
    for end in range(start + 1, len(lines)):
        candidate = lines[end].rstrip("\r\n")
        if candidate.startswith("#"):
            candidate_level = len(candidate) - len(candidate.lstrip("#"))
            if candidate_level <= level:
                return "".join(lines[start:end])
    return "".join(lines[start:])


def normalize_markdown_block(block: str) -> str:
    """Normalize line endings only; copied A1 bytes must otherwise remain exact."""
    return block.replace("\r\n", "\n").replace("\r", "\n")


def extract_pipe_table(markdown: str, header: str) -> str:
    lines = markdown.replace("\r\n", "\n").split("\n")
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == header)
    except StopIteration as exc:
        raise AssertionError(f"missing table header: {header}") from exc
    end = start
    while end < len(lines) and lines[end].strip().startswith("|"):
        end += 1
    return "\n".join(lines[start:end]).strip()


class A2AlgorithmSpecContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.spec_text = SPEC_PATH.read_text(encoding="utf-8")
        cls.claim_text = (ROOT / "claim_spec.md").read_text(encoding="utf-8")
        cls.ledger = load_ledger()

    def test_spec_has_required_headings(self) -> None:
        for heading in REQUIRED_HEADINGS:
            self.assertIn(heading, self.spec_text)

    def test_spec_is_utf8_lf_only_and_final_newline_terminated(self) -> None:
        raw = SPEC_PATH.read_bytes()
        raw.decode("utf-8")
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"\n"))

    def test_spec_declares_ledger_path_schema_and_every_fixture_id(self) -> None:
        self.assertIn("artifacts/a2_predicate_fixtures.json", self.spec_text)
        self.assertIn("A2_FIXTURES_V1", self.spec_text)

        fixture_ids = []
        for group in self.ledger["fixtures"].values():
            fixture_ids.extend(record["fixture_id"] for record in group)
        self.assertGreater(len(fixture_ids), 0)
        for fixture_id in fixture_ids:
            self.assertIn(fixture_id, self.spec_text)

    def test_spec_is_compact_and_has_exactly_one_final_lf(self) -> None:
        raw = SPEC_PATH.read_bytes()
        self.assertEqual(len(raw) - len(raw.rstrip(b"\n")), 1)
        self.assertLess(len(raw), 1_000_000)
        self.assertNotIn("Complete registered fixture ledger (verbatim)", self.spec_text)
        self.assertNotIn('"negative_raw"', self.spec_text)
        self.assertNotIn('"positive_reflected"', self.spec_text)
        self.assertIn("Raw coordinate/value traces remain authoritative in `artifacts/a2_predicate_fixtures.json`.", self.spec_text)

    @staticmethod
    def _trace_table_rows(fixture_records: list[dict]) -> list[tuple[str, ...]]:
        rows = []
        for fixture in fixture_records:
            for point in fixture.get("points", []):
                r, c = point["coordinate"]
                for scale_key, scale_records in point["scales"].items():
                    for orientation in ("H", "V"):
                        trace = scale_records[orientation]
                        if "scores" in point:
                            score = point["scores"][orientation]
                            score_value = score["score"]
                            mark_value = score["orientation_mark"]
                        else:
                            score_value = (
                                point["l_h"] if orientation == "H" else point["l_v"]
                            )
                            mark_value = point["orientation_marks"][orientation]
                        rows.append(
                            (
                                fixture["fixture_id"],
                                f"({r},{c})",
                                orientation,
                                scale_key,
                                str(trace["negative_sum"]),
                                str(trace["positive_sum"]),
                                str(trace["signed_response"]),
                                str(trace["magnitude"]),
                                str(trace["maximum"]),
                                str(trace["sign_consistent"]),
                                str(trace["tau"]),
                                str(trace["negative_neighbour_magnitude"]),
                                str(trace["positive_neighbour_magnitude"]),
                                str(score_value),
                                str(mark_value),
                                str(point["g_t"]),
                            )
                        )
        return rows

    @staticmethod
    def _parse_table_rows(markdown: str, header: str) -> list[tuple[str, ...]]:
        lines = extract_pipe_table(markdown, header).splitlines()
        rows = []
        for line in lines[2:]:
            cells = tuple(cell.strip() for cell in line.strip().strip("|").split("|"))
            if cells:
                rows.append(cells)
        return rows

    def test_spec_tables_recompute_against_registered_fixture_records(self) -> None:
        header = (
            "| fixture_id | coordinate | orientation | j | negative_sum | positive_sum | "
            "signed_response | magnitude | "
            "maximum | sign_consistent | tau | negative_neighbour_magnitude | "
            "positive_neighbour_magnitude | score | orientation_mark | g_t |"
        )
        eight_records = self.ledger["fixtures"]["eight_by_eight"]
        sixteen_records = self.ledger["fixtures"]["sixteen_by_sixteen"]
        eight_rows = self._parse_table_rows(self.spec_text, header)
        sixteen_start = self.spec_text.index("### Full paired response/maxima/sign table")
        sixteen_rows = self._parse_table_rows(self.spec_text[sixteen_start:], header)
        self.assertEqual(eight_rows, self._trace_table_rows(eight_records))
        self.assertEqual(sixteen_rows, self._trace_table_rows(sixteen_records))
        self.assertEqual(
            {row[0] for row in eight_rows},
            {record["fixture_id"] for record in eight_records if record.get("points")},
        )
        self.assertEqual(
            {row[0] for row in sixteen_rows},
            {record["fixture_id"] for record in sixteen_records},
        )

    def test_coordinate_fixture_is_geometry_only_and_renders_all_registered_fields(self) -> None:
        fixture = next(
            record
            for record in self.ledger["fixtures"]["eight_by_eight"]
            if record["fixture_id"] == "F8_REFLECT_COORDINATE_CODED"
        )
        self.assertIn("F8_REFLECT_COORDINATE_CODED — geometry/boundary-only", self.spec_text)
        self.assertIn("predicate-only fields are not applicable", self.spec_text)
        self.assertIn(fixture["image_formula"], self.spec_text)
        for row in fixture["image"]:
            self.assertIn("[" + ", ".join(str(value) for value in row) + "]", self.spec_text)
        reflection_header = "| axis_length | raw | reflected |"
        reflection_rows = self._parse_table_rows(self.spec_text, reflection_header)
        expected_reflection = [
            (str(check["axis_length"]), str(check["raw"]), str(check["reflected"]))
            for check in fixture["reflection_checks"]
        ]
        self.assertEqual(reflection_rows, expected_reflection)
        response_header = (
            "| coordinate | H negative_sum | H positive_sum | H signed_response | H magnitude | "
            "V negative_sum | V positive_sum | V signed_response | V magnitude |"
        )
        response_rows = self._parse_table_rows(self.spec_text, response_header)
        expected_response = []
        for check in fixture["response_checks"]:
            expected_response.append(
                (
                    f"({check['coordinate'][0]},{check['coordinate'][1]})",
                    str(check["H"]["negative_sum"]),
                    str(check["H"]["positive_sum"]),
                    str(check["H"]["signed_response"]),
                    str(check["H"]["magnitude"]),
                    str(check["V"]["negative_sum"]),
                    str(check["V"]["positive_sum"]),
                    str(check["V"]["signed_response"]),
                    str(check["V"]["magnitude"]),
                )
            )
        self.assertEqual(response_rows, expected_response)

    def test_spec_defines_sign_indicator_and_primary_threshold_floor_exactly(self) -> None:
        required = (
            "s_(j,o)(x) = sign_consistent_(j,o)(x) in {0,1}",
            "s_(j,o)(x)=1 iff sign_policy=OFF or",
            "ON_AT_PRIMARY_THRESHOLD` iff `A_(1,o)(x) >= tau_1`",
            "tau_1 = ceil(p*n_half(1)*(2^b-1)/q)",
        )
        for fragment in required:
            self.assertIn(fragment, self.spec_text)

    def test_spec_renders_16x16_configuration_representatives_boundaries_and_sha256(self) -> None:
        base = fixture_by_id("F16_RECTANGLE_BASE")
        translated = fixture_by_id("F16_RECTANGLE_TRANSLATED")
        self.assertIn("### Paired mask and configuration table", self.spec_text)
        for fixture in (base, translated):
            self.assertIn(fixture["fixture_id"], self.spec_text)
            self.assertIn(str(fixture["translation"]), self.spec_text)
            self.assertIn(str(fixture["mask"]["rows"]), self.spec_text)
            self.assertIn(str(fixture["mask"]["columns"]), self.spec_text)
            self.assertIn(str(fixture["config"]["weights"]), self.spec_text)
            self.assertIn(fixture["config"]["lambda"], self.spec_text)
            self.assertIn(fixture["config"]["fine_floor"], self.spec_text)
            self.assertIn(str(fixture["config"]["l_min"]), self.spec_text)
        self.assertIn("thresholds = [32, 128, 510]", self.spec_text)
        self.assertIn("### Representative derivations", self.spec_text)
        self.assertIn("### Separate boundary checks", self.spec_text)
        for fixture in (base, translated):
            for record in fixture["representative_derivations"]:
                coordinate = record["coordinate"]
                self.assertIn(f"({coordinate[0]},{coordinate[1]})", self.spec_text)
            for record in fixture["boundary_checks"]:
                coordinate = record["coordinate"]
                self.assertIn(f"({coordinate[0]},{coordinate[1]})", self.spec_text)
                self.assertIn(record["orientation"], self.spec_text)
        digest = hashlib.sha256(LEDGER_PATH.read_bytes()).hexdigest()
        self.assertIn(digest, self.spec_text)

    def test_spec_contains_approved_exact_formulas_and_orientation_multiplicity(self) -> None:
        required_fragments = (
            "s_j = 2^j",
            "h_j = 2^(j-1)",
            "n_half(j) = 2^(2j-1)",
            "C_(j,H) = left_sum - right_sum",
            "C_(j,V) = top_sum - bottom_sum",
            "Delta_H(j) = (0,1)",
            "Delta_V(j) = (1,0)",
            "q*A_(j,o)(x) >= p*n_half(j)*(2^b-1)",
            "L_o(x) = sum_j w_j*m_(j,o)(x)*s_(j,o)(x)",
            "g_T(x) = orientation_mark_H(x) OR orientation_mark_V(x)",
            "L_H",
            "L_V",
            "two forward updates",
            "two inverse updates",
        )
        for fragment in required_fragments:
            self.assertIn(fragment, self.spec_text)

    def test_spec_copies_retrieval_task_table_from_claim_spec(self) -> None:
        header = "| Task | Required output | Quantum claim allowed? |"
        self.assertEqual(
            normalize_markdown_block(extract_pipe_table(self.claim_text, header)),
            normalize_markdown_block(extract_pipe_table(self.spec_text, header)),
        )

    def test_spec_copies_frozen_input_comparator_and_family_blocks(self) -> None:
        headings = (
            "#### IM-0 — explicit classical image",
            "#### IM-1 — random-access intensity oracle",
            "#### IM-2 — quantum-native upstream data",
            "#### IM-3 — preprocessed classical data structure",
            "#### C-BB — matched black-box predicate search",
            "#### C-RAM — structure-exploiting image algorithm",
            "#### AF-1 — fixed-pixel-scale family",
            "#### AF-2 — scene-relative-scale family",
            "#### AF-3 — intermediate growth sensitivity",
        )
        for heading in headings:
            claim_block = normalize_markdown_block(extract_markdown_section(self.claim_text, heading))
            spec_block = normalize_markdown_block(extract_markdown_section(self.spec_text, heading))
            self.assertEqual(claim_block, spec_block, msg=heading)

    def test_spec_copies_dense_output_prohibition_and_required_model_language(self) -> None:
        required_text = (
            "T_dense",
            "no sublinear-output claim",
            "ordinary writable memory",
            "charged preprocessing/input costs",
            "duplicate",
            "component-tracing",
            "every speed statement names task, IM, AF, and comparator",
        )
        for fragment in required_text:
            self.assertIn(fragment, self.spec_text)

    def test_spec_bracketed_citations_resolve_to_registered_a1_keys(self) -> None:
        registered = {
            source["citation_key"]
            for source in json.loads((ROOT / "artifacts" / "a1_0_source_register.json").read_text(encoding="utf-8"))["sources"]
        }
        # Citation keys are registered source identifiers; regex character
        # classes such as [D] in the prescribed placeholder scan are not
        # citation tokens.
        tokens = set(re.findall(r"\[([A-Za-z][A-Za-z0-9]{4,})\]", self.spec_text))
        self.assertTrue(tokens)
        self.assertTrue(tokens <= registered, sorted(tokens - registered))

    def test_spec_has_no_unfinished_or_prohibited_firstness_markers(self) -> None:
        text = self.spec_text.upper()
        for marker in ("TBD", "TODO", "FIXME", "PLACEHOLDER"):
            self.assertNotIn(marker, text)
        for prohibited in (
            "first wavelet maxima",
            "first cross-scale edge",
            "first quantum wavelet edge",
            "first Grover",
        ):
            self.assertNotIn(prohibited, self.spec_text)

    def test_spec_records_frozen_grid_and_invalid_address_semantics(self) -> None:
        required = (
            "J in {2,3,4}; J=1 is single-scale ablation only",
            "lambda in {1/32,1/16,1/8,1/4}",
            "weights in {UNIFORM, COARSE_LINEAR}",
            "kappa in {1/2,3/4,1}",
            "sign policy in {OFF, ANCHOR_FINE}",
            "fine floor in {OFF, ON_AT_PRIMARY_THRESHOLD}",
            "invalid encodings have `g_T(x)=0`",
            "unmarked",
            "reflect_L",
            "multiplicity",
        )
        for fragment in required:
            self.assertIn(fragment, self.spec_text)


if __name__ == "__main__":
    unittest.main()
