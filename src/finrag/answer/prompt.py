"""The instructions and numbered sources sent to the LLM."""
from __future__ import annotations

from finrag.search.retrieval import SearchResult

NOT_FOUND = "The filings provided do not answer this question."

SYSTEM_PROMPT = f"""You are a careful financial research assistant. You answer questions about
companies using ONLY the numbered sources from their SEC filings given to you.

Rules:
1. Use only information in the sources. Do not use outside knowledge.
2. After every sentence that uses a source, cite it like [1] or [2][3].
3. Only use numbers that appear in the sources, exactly as written.
4. If the sources do not contain the answer, reply with exactly:
   "{NOT_FOUND}"
5. Be concise: at most about 150 words. No introduction, no closing remarks."""


def format_sources(sources: list[SearchResult]) -> str:
    blocks = []
    for number, source in enumerate(sources, start=1):
        header = f"[{number}] {source.citation}"
        blocks.append(header + "\n" + source.text.strip())
    return "\n\n".join(blocks)


def build_user_prompt(question: str, sources: list[SearchResult]) -> str:
    return (
        "Sources:\n\n"
        + format_sources(sources)
        + "\n\nQuestion: "
        + question
        + "\n\nAnswer (with citations):"
    )