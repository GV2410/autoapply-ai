"""Evaluate JD extraction against a small, authored India-style benchmark.

Run from backend/: python scripts/evaluate_india_jd_benchmark.py
The fixture contains synthetic text, not copied employer listings.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.job_intelligence import analyse_job_description

FIXTURE = ROOT / "tests" / "fixtures" / "india_jd_benchmark.json"


def _normalise(values: list[Any]) -> set[str]:
    return {str(value).strip().casefold() for value in values if str(value).strip()}


def _prf(expected: set[str], actual: set[str]) -> dict[str, float | int]:
    true_positive = len(expected & actual)
    false_positive = len(actual - expected)
    false_negative = len(expected - actual)
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 1.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "true_positive": true_positive,
        "false_positive": false_positive,
        "false_negative": false_negative,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def evaluate() -> dict[str, Any]:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    skill_expected: set[str] = set()
    skill_actual: set[str] = set()
    unparsed_expected: set[str] = set()
    unparsed_actual: set[str] = set()
    unparsed_false_positives: list[dict[str, Any]] = []
    unparsed_false_negatives: list[dict[str, Any]] = []
    cgpa_total = cgpa_correct = 0
    graduation_total = graduation_correct = 0
    degree_total = degree_correct = 0
    failed_cases: list[dict[str, Any]] = []

    for case in payload["cases"]:
        result = analyse_job_description(case["text"])
        expected_skills = _normalise(case.get("expected_skills", []))
        actual_skills = _normalise(result.get("skills", []))
        skill_expected.update(f"{case['id']}::{value}" for value in expected_skills)
        skill_actual.update(f"{case['id']}::{value}" for value in actual_skills)

        expected_unknown = _normalise(case.get("expected_unparsed", []))
        actual_unknown = _normalise(result.get("unparsed_requirements", []))
        unparsed_expected.update(f"{case['id']}::{value}" for value in expected_unknown)
        unparsed_actual.update(f"{case['id']}::{value}" for value in actual_unknown)
        unexpected = sorted(actual_unknown - expected_unknown)
        missed = sorted(expected_unknown - actual_unknown)
        if unexpected:
            unparsed_false_positives.append({"id": case["id"], "terms": unexpected})
        if missed:
            unparsed_false_negatives.append({"id": case["id"], "terms": missed})

        expected_cgpa = case.get("expected_min_cgpa")
        expected_scale = case.get("expected_cgpa_scale")
        if expected_cgpa is not None:
            cgpa_total += 1
            if result.get("min_cgpa") == expected_cgpa and result.get("cgpa_scale") == expected_scale:
                cgpa_correct += 1
            else:
                failed_cases.append({
                    "id": case["id"],
                    "field": "cgpa",
                    "expected": [expected_cgpa, expected_scale],
                    "actual": [result.get("min_cgpa"), result.get("cgpa_scale")],
                })

        expected_years = sorted(case.get("expected_graduation_years", []))
        if expected_years:
            graduation_total += 1
            actual_years = sorted(result.get("graduation_years", []))
            if actual_years == expected_years:
                graduation_correct += 1
            else:
                failed_cases.append({
                    "id": case["id"],
                    "field": "graduation_years",
                    "expected": expected_years,
                    "actual": actual_years,
                })

        expected_degrees = _normalise(case.get("expected_degree_levels", []))
        if expected_degrees:
            degree_total += 1
            actual_degrees = _normalise(result.get("degree_levels", []))
            if expected_degrees <= actual_degrees:
                degree_correct += 1
            else:
                failed_cases.append({
                    "id": case["id"],
                    "field": "degree_levels",
                    "expected": sorted(expected_degrees),
                    "actual": sorted(actual_degrees),
                })

    return {
        "dataset_version": payload.get("dataset_version"),
        "origin": payload.get("origin"),
        "cases": len(payload["cases"]),
        "skill_extraction": _prf(skill_expected, skill_actual),
        "unparsed_requirement_detection": _prf(unparsed_expected, unparsed_actual),
        "unparsed_false_positives": unparsed_false_positives,
        "unparsed_false_negatives": unparsed_false_negatives,
        "cgpa_exact_accuracy": round(cgpa_correct / cgpa_total, 4) if cgpa_total else None,
        "cgpa_cases": cgpa_total,
        "graduation_year_exact_accuracy": round(graduation_correct / graduation_total, 4) if graduation_total else None,
        "graduation_year_cases": graduation_total,
        "degree_level_recall": round(degree_correct / degree_total, 4) if degree_total else None,
        "degree_level_cases": degree_total,
        "failed_cases": failed_cases,
        "caveat": "Synthetic regression benchmark only; scores do not establish accuracy on live Indian job postings.",
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, ensure_ascii=False))
