import pytest

from finrag.config import PROJECT_ROOT
from finrag.evaluation.questions import load_questions, question_from_dict


def test_missing_expect_fields_mean_none():
    raw = {"id": "q1", "kind": "text", "question": "Apple risks?", "expect": {"tickers": ["AAPL"]}}
    question = question_from_dict(raw)
    assert question.expect.tickers == ["AAPL"]
    assert question.expect.metrics == []
    assert question.relevant is None


def test_unknown_kind_is_rejected():
    with pytest.raises(ValueError, match="kind"):
        question_from_dict({"id": "q1", "kind": "maybe", "question": "Hi?"})


def test_duplicate_ids_are_rejected(tmp_path):
    path = tmp_path / "questions.yaml"
    path.write_text(
        "- {id: q1, kind: text, question: 'A?'}\n"
        "- {id: q1, kind: text, question: 'B?'}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Duplicate"):
        load_questions(path)


def test_the_real_question_set_loads():
    questions = load_questions(PROJECT_ROOT / "eval" / "questions.yaml")
    assert len(questions) >= 20