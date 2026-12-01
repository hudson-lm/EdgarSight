from finrag.answer.pipeline import answer_question
from finrag.answer.prompt import NOT_FOUND
from tests.helpers import make_result


class FakeLLM:
    name = "fake"

    def __init__(self, reply: str):
        self.reply = reply
        self.prompts = []

    def complete(self, system: str, user: str) -> str:
        self.prompts.append(user)
        return self.reply


def fake_search(results):
    def search_fn(conn, embedder, query, filters, limit):
        return results
    return search_fn


def test_answer_with_citations():
    results = [make_result(1, "Apple depends on suppliers in Asia."), make_result(2, "Tariffs may rise.")]
    llm = FakeLLM("Apple relies on Asian suppliers [1], and tariffs could rise [2].")

    answer = answer_question(None, None, llm, "What are the risks?", search_fn=fake_search(results))

    assert answer.found
    assert answer.cited == [1, 2]
    assert answer.warnings == []
    assert "[1] AAPL 10-K" in llm.prompts[0]          # sources are numbered in the prompt
    assert "Question: What are the risks?" in llm.prompts[0]


def test_answer_without_citations_gets_a_warning():
    llm = FakeLLM("Apple has some risks.")
    answer = answer_question(None, None, llm, "Risks?", search_fn=fake_search([make_result(1, "text")]))
    assert any("no citations" in w for w in answer.warnings)


def test_not_found_answer():
    llm = FakeLLM(NOT_FOUND)
    answer = answer_question(None, None, llm, "CEO's favourite food?", search_fn=fake_search([make_result(1, "text")]))
    assert not answer.found
    assert answer.warnings == []


def test_no_search_results_skips_the_llm():
    llm = FakeLLM("should not be called")
    answer = answer_question(None, None, llm, "anything", search_fn=fake_search([]))
    assert not answer.found
    assert llm.prompts == []

def test_not_found_answer_drops_extra_text_and_citations():
    llm = FakeLLM(NOT_FOUND + " The sources only discuss stock plans [1][2].")
    answer = answer_question(None, None, llm, "Favourite food?", search_fn=fake_search([make_result(1, "a"), make_result(2, "b")]))
    assert answer.text == NOT_FOUND
    assert answer.cited == []

def test_facts_are_sent_first_and_numbers_are_checked():
    from finrag.router.facts import Fact

    facts = [Fact("NVDA", "revenue", 2025, "NVDA revenue, FY2025: $130.50 billion. Change: +114.2%.")]
    llm = FakeLLM("Revenue grew 114% to $130.50 billion [F1], driven by data centers [1]. Margins hit 99% [1].")
    results = [make_result(1, "Data Center revenue grew strongly.", ticker="NVDA")]

    answer = answer_question(None, None, llm, "NVDA revenue FY2025?", search_fn=fake_search(results), facts=facts)

    prompt = llm.prompts[0]
    assert prompt.index("[F1] NVDA revenue") < prompt.index("[1] NVDA 10-K")   # facts before sources
    assert answer.cited_facts == [1]
    assert answer.unverified_numbers == ["99"]                                  # invented figure flagged
    assert any("don't appear in the facts" in w for w in answer.warnings)


def test_facts_without_text_sources_still_get_an_answer():
    from finrag.router.facts import Fact

    facts = [Fact("NVDA", "revenue", 2025, "NVDA revenue, FY2025: $130.50 billion.")]
    llm = FakeLLM("NVIDIA's FY2025 revenue was $130.50 billion [F1].")
    answer = answer_question(None, None, llm, "NVDA revenue?", search_fn=fake_search([]), facts=facts)
    assert answer.found
    assert answer.cited_facts == [1]

def test_not_found_answer_keeps_the_missing_data_note():
    from finrag.router.facts import Fact

    note = "TSLA revenue: no data for FY2030 (latest available is FY2025)."
    facts = [Fact("TSLA", "revenue", 2030, note, available=False)]
    llm = FakeLLM(NOT_FOUND)
    answer = answer_question(None, None, llm, "TSLA revenue FY2030?", search_fn=fake_search([]), facts=facts)
    assert not answer.found
    assert answer.text == NOT_FOUND + " " + note