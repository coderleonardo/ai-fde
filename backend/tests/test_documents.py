import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.signin import as_both

client = TestClient(app, headers=as_both())
READS = "/api/claims/CLM-1001/reads"


def test_the_manual_has_fourteen_sections():
    sections = client.get("/api/documents/manual/sections").json()
    assert len(sections) == 14
    assert sections[0] == {"number": 1, "title": "1. Purpose and scope"}
    assert sections[-1] == {"number": 14, "title": "14. Records"}


def test_the_wording_has_twelve_sections():
    sections = client.get("/api/documents/wording/sections").json()
    assert len(sections) == 12
    assert sections[2]["title"] == "3. Trip Delay"


def test_an_unknown_document_is_404():
    assert client.get("/api/documents/evals/sections").status_code == 404


def test_reading_a_section_records_the_read():
    section = client.post(READS, json={"document": "manual", "number": 9}).json()
    assert section["title"] == "9. Repeat claims"
    assert section["text"].startswith("## 9. Repeat claims")
    assert "third claim within any 12 month period" in section["text"]
    assert "## 10." not in section["text"]
    client.post(READS, json={"document": "wording", "number": 3})
    reads = client.get(READS).json()
    assert [(r["document"], r["title"]) for r in reads] == [
        ("manual", "9. Repeat claims"),
        ("wording", "3. Trip Delay"),
    ]


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (READS, {"document": "manual", "number": 99}),
        (READS, {"document": "evals", "number": 1}),
        ("/api/claims/CLM-0000/reads", {"document": "manual", "number": 1}),
    ],
)
def test_unknown_sections_and_claims_are_404(path, body):
    assert client.post(path, json=body).status_code == 404
    assert client.get(READS).json() == []
