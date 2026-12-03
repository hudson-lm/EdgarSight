"""The instructions, facts and numbered sources sent to the LLM."""
from __future__ import annotations

from finrag.router.facts import Fact
from finrag.search.retrieval import SearchResult

NOT_FOUND = "The filings provided do not answer this question."

INTRO = """You are a careful financial research assistant. You answer questions about
companies using ONLY the material from their SEC filings given to you."""

FACT_RULE = """Facts [F1], [F2], ... are exact figures calculated from the company's financial
   data, including the change from the previous year. Take numbers from them
   first, copied exactly as written, and cite them like [F1]. Only the facts
   listed exist: never cite a fact number that is not in the list."""


def build_system_prompt(has_facts: bool) -> str:
    """The rules, numbered. The fact rule is only included when there are facts.

    A text question has no facts, and describing [F1] anyway made the model
    cite its text sources as [F1], [F2], ... instead of [1], [2], ...
    """
    rules = []
    rules.append("Use only the material below. Do not use outside knowledge.")
    if has_facts:
        rules.append(FACT_RULE)
    rules.append(
        "Text sources [1], [2], ... are passages from the filings. Use them to explain\n"
        "   what happened and why. Cite them like [1] or [2][3]."
    )
    rules.append(
        "Never calculate, round or estimate numbers yourself. Only use numbers that\n"
        "   appear in the material."
    )
    rules.append(f'If the material does not answer the question, reply with exactly:\n   "{NOT_FOUND}"')
    rules.append(
        "Be concise: at most about 150 words. Plain sentences only: no tables, no bold,\n"
        "   no bullet points, no introduction, no closing remarks."
    )

    lines = [INTRO, "", "Rules:"]
    for number, rule in enumerate(rules, start=1):
        lines.append(f"{number}. {rule}")
    return "\n".join(lines)


def format_facts(facts: list[Fact]) -> str:
    lines = []
    for number, fact in enumerate(facts, start=1):
        lines.append(f"[F{number}] {fact.text}")
    return "\n".join(lines)


def format_sources(sources: list[SearchResult]) -> str:
    blocks = []
    for number, source in enumerate(sources, start=1):
        header = f"[{number}] {source.citation}"
        blocks.append(header + "\n" + source.text.strip())
    return "\n\n".join(blocks)


def build_user_prompt(
    question: str, sources: list[SearchResult], facts: list[Fact] | None = None
) -> str:
    parts = []
    if facts:
        header = f"Facts [F1] to [F{len(facts)}] (exact figures from the financial data):"
        parts.append(header + "\n" + format_facts(facts))
    if sources:
        parts.append("Sources:\n\n" + format_sources(sources))
    parts.append("Question: " + question)
    parts.append("Answer (with citations):")
    return "\n\n".join(parts)