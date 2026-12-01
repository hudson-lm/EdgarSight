"""The instructions, facts and numbered sources sent to the LLM."""
from __future__ import annotations

from finrag.router.facts import Fact
from finrag.search.retrieval import SearchResult

NOT_FOUND = "The filings provided do not answer this question."

SYSTEM_PROMPT = f"""You are a careful financial research assistant. You answer questions about
companies using ONLY the facts and numbered sources from their SEC filings given to you.

Rules:
1. Use only the facts and sources. Do not use outside knowledge.
2. Facts [F1], [F2], ... are exact figures calculated from the company's financial
   data, including the change from the previous year. Take numbers from them
   first, copied exactly as written, and cite them like [F1]. Only the facts
   listed exist: never cite a fact number that is not in the list.
3. Text sources [1], [2], ... are passages from the filings. Use them to explain
   what happened and why. Cite them like [1] or [2][3].
4. Never calculate, round or estimate numbers yourself. Only use numbers that
   appear in the facts or sources.
5. If neither the facts nor the sources answer the question, reply with exactly:
   "{NOT_FOUND}"
6. Be concise: at most about 150 words. Plain sentences only: no tables, no bold,
   no bullet points, no introduction, no closing remarks."""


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