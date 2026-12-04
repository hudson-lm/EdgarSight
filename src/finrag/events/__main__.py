"""Run the event study and print the results.

    python -m finrag.events
    python -m finrag.events --model beta
"""
from __future__ import annotations

import argparse

import pandas as pd

from finrag.config import get_settings
from finrag.db.connection import connect
from finrag.events.study import load_events, load_returns, run_study, summary_table


def format_table(table: pd.DataFrame) -> str:
    lines = ["  window        n    mean CAR   median      t     95% interval        positive"]
    for window, row in table.iterrows():
        lines.append(
            f"  {window:11} {int(row['n']):4}  {row['mean']:+8.2%}  {row['median']:+8.2%}  "
            f"{row['t']:+6.2f}   [{row['ci_low']:+7.2%}, {row['ci_high']:+7.2%}]   {row['positive']:6.0%}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Event study of stock returns around 10-K and 10-Q filings")
    parser.add_argument("--model", choices=["market", "beta"], default="market")
    args = parser.parse_args(argv)

    with connect() as conn:
        events = load_events(conn)
        returns = load_returns(conn)

    study = run_study(events, returns)
    one_model = study[study["model"] == args.model]

    print(f"{len(events)} filings. When they were accepted (New York time):")
    for name, count in one_model["session"].value_counts().items():
        print(f"  {name:16} {count}")

    if args.model == "market":
        print("\nAbnormal return = stock return - SPY return")
    else:
        print("\nAbnormal return = stock return - (alpha + beta x SPY return), fitted on days -250 to -30")

    for form in [None, "10-K", "10-Q"]:
        label = "All filings" if form is None else f"{form} only"
        print(f"\n{label}:")
        print(format_table(summary_table(study, args.model, form)))

    out_dir = get_settings().data_dir / "events"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "event_study.csv"
    study.to_csv(path, index=False)
    print(f"\nEvery filing's CARs saved to {path}")
    print("Note: filings overlap in time and move with each other, so these t-statistics are optimistic.")


if __name__ == "__main__":
    main()