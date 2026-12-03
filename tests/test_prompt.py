from finrag.answer.prompt import NOT_FOUND, build_system_prompt


def test_fact_rule_only_when_there_are_facts():
    assert "[F1]" in build_system_prompt(has_facts=True)
    assert "[F" not in build_system_prompt(has_facts=False)


def test_rules_are_numbered_without_gaps():
    prompt = build_system_prompt(has_facts=False)
    assert "1. Use only the material" in prompt
    assert "5. Be concise" in prompt
    assert NOT_FOUND in prompt