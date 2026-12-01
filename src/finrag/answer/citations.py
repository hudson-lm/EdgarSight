"""Check the [n] and [Fn] citations in an answer against what we actually sent."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# [3] cites text source 3; [F2] cites fact 2.
CITATION = re.compile(r"\[(F?)(\d+)\]")


@dataclass(frozen=True)
class CitationCheck:
    cited: list[int]                 # valid text sources used, in order of first use
    invalid: list[int]               # text source numbers that don't exist
    cited_facts: list[int] = field(default_factory=list)
    invalid_facts: list[int] = field(default_factory=list)


def check_citations(answer: str, n_sources: int, n_facts: int = 0) -> CitationCheck:
    cited = []
    invalid = []
    cited_facts = []
    invalid_facts = []

    for match in CITATION.finditer(answer):
        is_fact = match.group(1) == "F"
        number = int(match.group(2))

        if is_fact:
            if 1 <= number <= n_facts:
                if number not in cited_facts:
                    cited_facts.append(number)
            elif number not in invalid_facts:
                invalid_facts.append(number)
        else:
            if 1 <= number <= n_sources:
                if number not in cited:
                    cited.append(number)
            elif number not in invalid:
                invalid.append(number)

    return CitationCheck(cited, invalid, cited_facts, invalid_facts)