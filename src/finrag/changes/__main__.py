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
        changes, skipped = build_changes(conn)
        summary = conn.execute(
            """
            SELECT f.form, sc.title, COUNT(*),
                   AVG(sc.new_share), MAX(sc.new_share), AVG(sc.change_score)
            FROM section_changes sc
            JOIN filings f ON f.accession_number = sc.accession_number
            GROUP BY f.form, sc.title
            ORDER BY f.form, sc.title
            """
        ).fetchall()
        biggest = conn.execute(
            """
            SELECT c.ticker, f.form, f.filing_date, sc.title, sc.new_share, sc.change_score,
                   sc.n_added, sc.n_removed, sc.n_sentences, sc.added_sentences
            FROM section_changes sc
            JOIN filings f ON f.accession_number = sc.accession_number
            JOIN companies c ON c.cik = f.cik
            ORDER BY sc.new_share DESC
            LIMIT %s
            """,
            (TOP,),
        ).fetchall()

    print(f"{len(changes)} year-over-year pairs compared, {skipped} skipped "
          "(a side was empty or only a short pointer to the 10-K).\n")
    print("new share    = share of this year's sentences that are new (wording, not numbers)")
    print("change score = 1 - cosine similarity of word counts (research measure; small because")
    print("               common words dominate)\n")
    print("  form   section                                pairs   avg new share   max new share   avg change score")
    for form, title, count, average, largest, cosine_change in summary:
        print(f"  {form:5}  {title:38} {count:5}   {average:13.1%}   {largest:13.1%}   {cosine_change:15.4f}")

    print(f"\nThe {TOP} biggest changes (by share of new sentences):")
    for ticker, form, filed, title, share, score, added, removed, total, _ in biggest:
        print(f"  {ticker:5} {form:5} filed {filed}  {title:38} new {share:5.1%}  "
              f"score {score:.4f}  +{added} / -{removed} sentences (of {total})")

    if biggest:
        ticker, form, filed, title, *_, added_sentences = biggest[0]
        print(f"\nExample, sentences added in {ticker} {form} filed {filed}, {title}:")
        for sentence in added_sentences[:5]:
            print(textwrap.fill(sentence, width=100, initial_indent="  - ", subsequent_indent="    "))

if __name__ == "__main__":
    main()