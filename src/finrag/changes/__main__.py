"""Score how much Risk Factors and MD&A changed versus a year earlier.

    python -m finrag.changes
"""
from __future__ import annotations

import textwrap

from finrag.db.connection import connect
from finrag.changes.loader import build_changes

TOP = 10


def main() -> None:
    with connect() as conn:
        build_changes(conn)
        summary = conn.execute(
            """
            SELECT f.form, sc.title, COUNT(*), AVG(sc.change_score), MAX(sc.change_score)
            FROM section_changes sc
            JOIN filings f ON f.accession_number = sc.accession_number
            GROUP BY f.form, sc.title
            ORDER BY f.form, sc.title
            """
        ).fetchall()
        biggest = conn.execute(
            """
            SELECT c.ticker, f.form, f.filing_date, sc.title, sc.change_score,
                   sc.n_added, sc.n_removed, sc.n_sentences, sc.added_sentences
            FROM section_changes sc
            JOIN filings f ON f.accession_number = sc.accession_number
            JOIN companies c ON c.cik = f.cik
            ORDER BY sc.change_score DESC
            LIMIT %s
            """,
            (TOP,),
        ).fetchall()

    print("Change score = 1 - cosine similarity of word counts (0 = same wording, 1 = nothing in common)\n")
    print("  form   section                                pairs   average   largest")
    for form, title, count, average, largest in summary:
        print(f"  {form:5}  {title:38} {count:5}   {average:7.3f}   {largest:7.3f}")

    print(f"\nThe {TOP} biggest changes:")
    for ticker, form, filed, title, score, added, removed, total, _ in biggest:
        print(f"  {ticker:5} {form:5} filed {filed}  {title:38} score {score:.3f}  "
              f"+{added} / -{removed} sentences (of {total})")

    if biggest:
        ticker, form, filed, title, *_, added_sentences = biggest[0]
        print(f"\nExample, sentences added in {ticker} {form} filed {filed}, {title}:")
        for sentence in added_sentences[:5]:
            print(textwrap.fill(sentence, width=100, initial_indent="  - ", subsequent_indent="    "))


if __name__ == "__main__":
    main()