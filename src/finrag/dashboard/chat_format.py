"""Turn an Answer into text and rows for the chat page.

No Streamlit here: plain functions, so they are easy to test.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from finrag.answer.pipeline import Answer
from finrag.search.snippets import snippet

SOURCE_CITATION = re.compile(r"\[(\d+)\]")   # [3], not [F3]


@dataclass
class ChatTurn:
    """One question and what came back. Kept in the page's session state."""
    question: str
    understood: str = ""            # plan.describe(), e.g. "companies: NVDA; years: FY2025"
    answer: Answer | None = None
    error: str = ""                 # filled when the LLM or database failed


@dataclass(frozen=True)
class SourceRow:
    number: int
    citation: str
    url: str
    cited: bool
    preview: str


@dataclass(frozen=True)
class FactRow:
    label: str                      # "F1"
    text: str
    cited: bool
    available: bool


def escape_dollars(text: str) -> str:
    """Streamlit reads $...$ as maths, so "$130.50 billion to $60.92" turns into a formula."""
    return text.replace("$", "\\$")


def link_citations(text: str, sources: list) -> str:
    """Make [n] a link to source n's filing, so a reader can check it in one click.

    [F1] facts have no web page, so they stay as they are. A number that has no
    source (an invalid citation) also stays as it is.
    """
    def replace(match: re.Match) -> str:
        number = int(match.group(1))
        if 1 <= number <= len(sources):
            url = sources[number - 1].url
            return f"[[{number}]]({url})"
        return match.group(0)

    return SOURCE_CITATION.sub(replace, text)


def answer_markdown(answer: Answer) -> str:
    """The answer text, ready for st.markdown: dollars escaped, then citations linked."""
    text = escape_dollars(answer.text)
    return link_citations(text, answer.sources)


def source_rows(answer: Answer, question: str) -> list[SourceRow]:
    rows = []
    for number, source in enumerate(answer.sources, start=1):
        rows.append(SourceRow(
            number=number,
            citation=source.citation,
            url=source.url,
            cited=number in answer.cited,
            preview=snippet(source.text, question, width=280),
        ))
    return rows


def fact_rows(answer: Answer) -> list[FactRow]:
    rows = []
    for number, fact in enumerate(answer.facts, start=1):
        rows.append(FactRow(
            label=f"F{number}",
            text=fact.text,
            cited=number in answer.cited_facts,
            available=fact.available,
        ))
    return rows


def footer_text(answer: Answer) -> str:
    return f"{answer.model} · {answer.seconds:.0f} seconds"