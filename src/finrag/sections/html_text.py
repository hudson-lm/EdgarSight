"""Turn an SEC filing (inline XBRL HTML) into clean plain text, one block per line."""
from __future__ import annotations

import re
import warnings

from bs4 import BeautifulSoup, NavigableString, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

BLOCK_TAGS = [
    "p", "div", "li", "ul", "ol", "table", "section", "article",
    "h1", "h2", "h3", "h4", "h5", "h6", "center", "blockquote",
]

PAGE_NUMBER = re.compile(r"^\d{1,3}$") 


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")

    # 1. Remove things a reader never sees.
    for tag in soup.find_all(["script", "style", "ix:header"]):
        tag.decompose()  # ix:header holds hidden XBRL data, not readable text

    # 2. Tables: one line per row, cells separated by " | ".
    for row in soup.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in row.find_all(["td", "th"])]
        cells = [c for c in cells if c]
        row.replace_with(NavigableString("\n" + " | ".join(cells) + "\n"))

    # 3. Line breaks around block elements.
    for br in soup.find_all("br"):
        br.replace_with(NavigableString("\n"))
    for tag in soup.find_all(BLOCK_TAGS):
        tag.insert_before(NavigableString("\n"))
        tag.insert_after(NavigableString("\n"))

    # 4. Tidy whitespace: non-breaking spaces, runs of spaces, empty lines.
    #    Also drop NUL characters, which Postgres refuses to store in TEXT.
    text = soup.get_text().replace("\xa0", " ").replace("\x00", "")
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line and not PAGE_NUMBER.match(line))