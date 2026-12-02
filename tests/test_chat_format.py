from finrag.answer.pipeline import Answer
from finrag.dashboard.chat_format import (
    answer_markdown, escape_dollars, fact_rows, link_citations, source_rows,
)
from finrag.router.facts import Fact
from tests.helpers import make_result


def make_answer(text, sources, cited=None, facts=None, cited_facts=None) -> Answer:
    return Answer(
        question="q", text=text, sources=sources, cited=cited or [], invalid_citations=[],
        found=True, model="fake", seconds=1.0, facts=facts or [], cited_facts=cited_facts or [],
    )


def test_dollars_are_escaped_for_streamlit():
    assert escape_dollars("from $60.92 to $130.50") == "from \\$60.92 to \\$130.50"


def test_source_citations_become_links_and_facts_do_not():
    sources = [make_result(1, "a"), make_result(2, "b")]
    text = link_citations("Grew [F1], driven by demand [2][1]. Bad [7].", sources)
    assert "[F1]" in text
    assert "[[2]](https://sec.gov/2)" in text
    assert "[[1]](https://sec.gov/1)" in text
    assert "Bad [7]." in text            # no source 7, so no link


def test_answer_markdown_escapes_before_linking():
    answer = make_answer("Revenue was $130.50 billion [1].", [make_result(1, "a")])
    assert answer_markdown(answer) == "Revenue was \\$130.50 billion [[1]](https://sec.gov/1)."


def test_rows_mark_what_was_cited():
    sources = [make_result(1, "Tariffs may rise."), make_result(2, "Other text.")]
    facts = [
        Fact("AAPL", "revenue", 2025, "AAPL revenue ..."),
        Fact("AAPL", "revenue", 2030, "no data", available=False),
    ]
    answer = make_answer("x", sources, cited=[1], facts=facts, cited_facts=[1])

    sources_out = source_rows(answer, "tariffs")
    assert [row.cited for row in sources_out] == [True, False]
    assert "Tariffs" in sources_out[0].preview

    facts_out = fact_rows(answer)
    assert [row.label for row in facts_out] == ["F1", "F2"]
    assert facts_out[0].cited
    assert not facts_out[1].available