import json

import pytest

from searchbench.gateway import fixture_report
from searchbench.task import CLICKUP, CLICKUP_LIMIT, GOLD_DATE, LINEAR, Report, on_domain, parse_report, score


def test_schema_and_citation_provenance():
    report = parse_report(fixture_report("agent", GOLD_DATE), GOLD_DATE)
    metrics = score(report, {LINEAR, CLICKUP, CLICKUP_LIMIT})
    assert metrics["correct_slots_against_reference"] == 6
    assert metrics["retrieved_citations"] == 6
    assert metrics["human_entailment"] is None
    assert not on_domain("https://linear.app.attacker.example/pricing", "linear.app")
    assert on_domain(CLICKUP_LIMIT, "clickup.com")


def test_schema_rejects_missing_wrong_date_and_unsupported_values():
    body = json.loads(fixture_report("agent", GOLD_DATE))
    with pytest.raises(ValueError):
        parse_report(json.dumps(body), "2026-11-22")
    body["facts"][0]["value"] = "$16"
    with pytest.raises(ValueError):
        Report.model_validate(body)
    body["facts"][0]["value"] = "16"
    body["facts"][0]["citations"] = []
    with pytest.raises(ValueError):
        Report.model_validate(body)


def test_unresolved_statuses_and_fenced_output():
    conflict = parse_report(fixture_report("conflict", GOLD_DATE), GOLD_DATE)
    fact = next(fact for fact in conflict.facts if fact.id == "clickup_automations")
    assert fact.status == "conflicting"
    assert fact.value is None and len(fact.citations) == 2
    fence = chr(96) * 3
    formatted = fence + "json\n" + fixture_report("missing", GOLD_DATE) + "\n" + fence
    missing = parse_report(formatted, GOLD_DATE)
    assert sum(fact.status == "unknown" for fact in missing.facts) == 1
