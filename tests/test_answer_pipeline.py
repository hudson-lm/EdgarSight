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