"""Data governance's seven files, read once when the process starts, and a plain
function for each of the context layer's tools.

Every answer names the file it came from with that file's source: its system, owner
and review date.
"""

import re
from pathlib import Path
from typing import Any, Literal

import yaml
from mcp.server.fastmcp.exceptions import ToolError

FOLDER = Path(__file__).parent
HEADING = re.compile(r"^## (\d+)\. (.+)$", re.MULTILINE)
Document = Literal["wording", "manual"]
Record = Literal["claim", "policy", "previous_claim"]
Plan = Literal["economy", "premium", "first"]
DOCUMENTS = {"wording": "policy_wording.md", "manual": "claims_manual.md"}
TABLES = (
    "data_dictionary.yaml",
    "glossary.yaml",
    "plans.yaml",
    "claim_rules.yaml",
    "reference_data.yaml",
)


def read_table(name: str) -> dict:
    """A YAML file, with its source at the top."""
    return yaml.safe_load((FOLDER / name).read_text(encoding="utf-8"))


def read_document(name: str) -> tuple[dict, str]:
    """A document's front matter, its source and version, and the rest of it."""
    _, front, body = (FOLDER / name).read_text(encoding="utf-8").split("---\n", 2)
    return yaml.safe_load(front), body


def split(document: str, body: str) -> list[dict]:
    """A document's numbered sections, each tagged with its document, number and
    title."""
    headings = list(HEADING.finditer(body))
    ends = [h.start() for h in headings[1:]] + [len(body)]
    return [
        {
            "document": document,
            "number": int(heading[1]),
            "title": f"{heading[1]}. {heading[2]}",
            "text": body[heading.start() : end].strip(),
            "file": DOCUMENTS[document],
        }
        for heading, end in zip(headings, ends, strict=True)
    ]


TABLE = {name: read_table(name) for name in TABLES}
FRONT = {}
SECTIONS: list[dict] = []
for key, name in DOCUMENTS.items():
    FRONT[name], body = read_document(name)
    SECTIONS += split(key, body)
SOURCES = {name: table["source"] for name, table in (TABLE | FRONT).items()}


def answer(file: str, **content: Any) -> dict:
    """An answer, naming its file and the file's source."""
    return {**content, "file": file, "source": SOURCES[file]}


def matches(query: str, text: str) -> bool:
    """Whether the text holds every word of the query, whatever its case."""
    words = query.casefold().split()
    return all(word in text.casefold() for word in words)


def lookup_term(term: str) -> dict:
    """Look up a term the policy wording defines, with the sections it comes from."""
    terms = TABLE["glossary.yaml"]["terms"]
    found = [t for t in terms if t["term"].casefold() == term.strip().casefold()]
    if not found:
        known = [t["term"] for t in terms]
        return answer("glossary.yaml", term=term, defined=False, terms=known)
    return answer("glossary.yaml", defined=True, **found[0])


def describe_fields(record: Record) -> dict:
    """Describe the fields of a claim, a policy or a previous claim."""
    records = TABLE["data_dictionary.yaml"]["records"]
    found = next(r for r in records if r["record"] == record)
    return answer("data_dictionary.yaml", **found)


def get_plan(plan: Plan) -> dict:
    """Read a plan's limits, waiting periods and deductible, and the add-ons."""
    plans = TABLE["plans.yaml"]
    return answer(
        "plans.yaml",
        plan=next(p for p in plans["plans"] if p["plan"] == plan),
        deductible_applies_to=plans["deductible_applies_to"],
        add_ons=plans["add_ons"],
    )


def get_claim_rules() -> dict:
    """Read the rules claims operations applies to every claim."""
    return answer("claim_rules.yaml", rules=TABLE["claim_rules.yaml"]["rules"])


def search_reference_data(query: str) -> dict:
    """Find the outside facts, such as storms, strikes and prices, with every word."""
    facts = [
        {"topic": topic["topic"], "fact": fact}
        for topic in TABLE["reference_data.yaml"]["topics"]
        for fact in topic["facts"]
        if matches(query, fact)
    ]
    return answer("reference_data.yaml", query=query, facts=facts)


def search_documents(query: str) -> dict:
    """Find the sections of the wording and the manual that hold every word."""
    found = [
        {
            "document": s["document"],
            "number": s["number"],
            "title": s["title"],
            "file": s["file"],
            "source": SOURCES[s["file"]],
        }
        for s in SECTIONS
        if matches(query, s["text"])
    ]
    return {"query": query, "sections": found}


def read_section(document: Document, number: int) -> dict:
    """Read one numbered section of the policy wording or the claims manual."""
    sections = [s for s in SECTIONS if s["document"] == document]
    found = [s for s in sections if s["number"] == number]
    if not found:
        titles = "; ".join(s["title"] for s in sections)
        raise ToolError(f"No section {number} in the {document}. It has: {titles}")
    section = found[0]
    return answer(
        section["file"],
        document=document,
        number=number,
        title=section["title"],
        text=section["text"],
    )


TOOLS = [
    lookup_term,
    describe_fields,
    get_plan,
    get_claim_rules,
    search_reference_data,
    search_documents,
    read_section,
]
