import json
from pathlib import Path

from scripts.evaluate_india_jd_benchmark import evaluate


FIXTURE = Path(__file__).parent / "fixtures" / "india_jd_benchmark.json"


def test_india_benchmark_contains_only_authored_synthetic_examples():
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert payload["origin"] == "synthetic_authored"
    assert len(payload["cases"]) >= 18
    assert len({item["id"] for item in payload["cases"]}) == len(payload["cases"])
    assert all(len(item["text"]) >= 40 for item in payload["cases"])


def test_india_jd_benchmark_meets_minimum_regression_quality_gates():
    result = evaluate()
    assert result["cases"] >= 18
    assert result["skill_extraction"]["precision"] >= 0.90, result
    assert result["skill_extraction"]["recall"] >= 0.90, result
    assert result["cgpa_exact_accuracy"] >= 0.90, result
    assert result["graduation_year_exact_accuracy"] >= 0.85, result
    assert result["degree_level_recall"] >= 0.90, result
    assert result["unparsed_requirement_detection"]["precision"] >= 0.80, result
    assert result["unparsed_requirement_detection"]["recall"] >= 0.80, result
    assert isinstance(result["unparsed_false_positives"], list)
    assert isinstance(result["unparsed_false_negatives"], list)
    assert "do not establish accuracy on live" in result["caveat"]
