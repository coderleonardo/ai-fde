from pathlib import Path

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from context import files

GLOSSARY = {"system": "The policy wording, version 2026.1", "owner": "Legal"}


def test_a_term_is_found_whatever_its_case():
    found = files.lookup_term("covered TRIP")
    assert found["term"] == "Covered trip"
    assert found["defined"] is True
    assert found["sections"] == [12]
    assert found["file"] == "glossary.yaml"
    assert found["source"].items() >= GLOSSARY.items()


def test_an_unknown_term_gets_the_terms_the_glossary_defines():
    found = files.lookup_term("Teleportation")
    assert found["defined"] is False
    assert "Carrier" in found["terms"]
    assert found["file"] == "glossary.yaml"


def test_the_fields_of_each_record():
    for record in ("claim", "policy", "previous_claim"):
        found = files.describe_fields(record)
        assert found["record"] == record
        assert found["fields"]
        assert found["source"]["owner"] == "Data governance"
    claim = files.describe_fields("claim")
    fields = {f["field"] for f in claim["fields"]}
    assert {"decision.calculation", "decision.decided_by"} <= fields


def test_a_plan_with_its_deductible_and_the_add_ons():
    found = files.get_plan("premium")
    assert found["plan"]["deductible"] == 50
    assert found["deductible_applies_to"] == ["baggage", "emergency_medical"]
    assert {a["add_on"] for a in found["add_ons"]} >= {"electronics_plus"}
    assert found["file"] == "plans.yaml"
    assert found["source"]["system"] == "Policy administration"


def test_the_claim_rules():
    found = files.get_claim_rules()
    assert {r["rule"] for r in found["rules"]} >= {"filing_window", "repeat_claims"}
    assert found["file"] == "claim_rules.yaml"


def test_reference_data_holds_every_word_of_the_query():
    found = files.search_reference_data("LISBON strike")
    assert [f["topic"] for f in found["facts"]] == ["events"]
    assert "Portugal's air traffic controllers" in found["facts"][0]["fact"]
    assert files.search_reference_data("Lisbon giraffe")["facts"] == []
    assert found["file"] == "reference_data.yaml"


def test_a_search_of_the_documents_names_each_sections_file():
    found = files.search_documents("deductible")["sections"]
    assert {s["file"] for s in found} == {"policy_wording.md", "claims_manual.md"}
    assert all(s["source"]["reviewed"] for s in found)
    assert files.search_documents("deductible giraffe zebra")["sections"] == []


def test_a_section_is_read_without_the_front_matter():
    found = files.read_section("manual", 14)
    assert found["title"] == "14. Records"
    assert found["text"].startswith("## 14. Records")
    assert "---" not in found["text"]
    assert found["file"] == "claims_manual.md"
    assert found["source"]["owner"] == "Head of claims operations"
    wording = files.read_section("wording", 3)
    assert wording["title"] == "3. Trip Delay"
    assert "## 4." not in wording["text"]


def test_a_section_that_doesnt_exist_is_refused_with_the_documents_sections():
    with pytest.raises(ToolError, match="No section 99 in the manual") as refused:
        files.read_section("manual", 99)
    assert "14. Records" in str(refused.value)


def test_the_files_are_read_once(monkeypatch):
    def no_disk(*args, **kwargs):
        raise AssertionError("a tool read a file after the process started")

    monkeypatch.setattr(Path, "read_text", no_disk)
    files.lookup_term("Carrier")
    files.read_section("wording", 12)
    files.search_documents("strike")
    files.get_plan("first")
