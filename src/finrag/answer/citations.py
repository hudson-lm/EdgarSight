"""Check the [n] citations in an answer against the sources we actually sent."""
from __future__ import annotations

import re
from dataclasses import dataclass

CITATION = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True)
class CitationCheck:
    cited: list[int]     # valid source numbers used, in order of first use
    invalid: list[int]   # numbers that point to no source (e.g. [9] with 6 sources)


def check_citations(answer: str, n_sources: int) -> CitationCheck:
    cited = []
    invalid = []
    for match in CITATION.finditer(answer):
        number = int(match.group(1))
        if 1 <= number <= n_sources:
            if number not in cited:
                cited.append(number)
        elif number not in invalid:
            invalid.append(number)
    return CitationCheck(cited=cited, invalid=invalid)