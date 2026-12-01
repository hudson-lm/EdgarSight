"""The labelled question set used to measure EdgarSight (eval/questions.yaml)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from finrag.config import PROJECT_ROOT

QUESTIONS_FILE = PROJECT_ROOT / "eval" / "questions.yaml"

# number:  a figure question, answered from the XBRL facts
# text:    a "what does the filing say" question, answered from passages
# refusal: the filings cannot answer it, so the right answer is NOT_FOUND
KINDS = {"number", "text", "refusal"}


@dataclass(frozen=True)
class Expected:
    """What the router should extract. A field left out of the YAML means "none"."""
    tickers: list[str] = field(default_factory=list)
    fiscal_years: list[int] = field(default_factory=list)
    metrics: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Relevant:
    """What a useful source looks like. Every field that is set must match."""
    tickers: list[str] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)   # any of these section titles
    keywords: list[str] = field(default_factory=list)   # at least one must appear in the text


@dataclass(frozen=True)
class EvalQuestion:
    id: str
    kind: str
    question: str
    expect: Expected
    relevant: Relevant | None = None   # None: not used in the retrieval scores


def question_from_dict(raw: dict) -> EvalQuestion:
    question_id = raw.get("id")
    if not question_id:
        raise ValueError(f"A question has no id: {raw}")

    kind = raw.get("kind")
    if kind not in KINDS:
        raise ValueError(f"{question_id}: kind must be one of {sorted(KINDS)}, got {kind!r}")

    text = raw.get("question", "").strip()
    if not text:
        raise ValueError(f"{question_id}: the question text is empty")

    expect_raw = raw.get("expect") or {}
    expect = Expected(
        tickers=list(expect_raw.get("tickers", [])),
        fiscal_years=list(expect_raw.get("fiscal_years", [])),
        metrics=list(expect_raw.get("metrics", [])),
    )

    relevant = None
    relevant_raw = raw.get("relevant")
    if relevant_raw:
        relevant = Relevant(
            tickers=list(relevant_raw.get("tickers", [])),
            sections=list(relevant_raw.get("sections", [])),
            keywords=list(relevant_raw.get("keywords", [])),
        )

    return EvalQuestion(question_id, kind, text, expect, relevant)


def load_questions(path: Path = QUESTIONS_FILE) -> list[EvalQuestion]:
    with open(path, encoding="utf-8") as file:
        raw_list = yaml.safe_load(file) or []

    questions = []
    seen_ids = set()
    for raw in raw_list:
        question = question_from_dict(raw)
        if question.id in seen_ids:
            raise ValueError(f"Duplicate question id: {question.id}")
        seen_ids.add(question.id)
        questions.append(question)
    return questions