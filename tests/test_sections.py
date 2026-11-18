from finrag.sections.html_text import html_to_text
from finrag.sections.items import find_sections, missing_key_items

FILLER = "Lorem ipsum dolor sit amet. " * 40  # about 1,100 characters

FAKE_10K = f"""<html><body>
<ix:header><div>hidden XBRL data</div></ix:header>
<table>
  <tr><td>Part I</td></tr>
  <tr><td>Item 1.</td><td>Business</td><td>1</td></tr>
  <tr><td>Item 1A.</td><td>Risk Factors</td><td>5</td></tr>
  <tr><td>Part II</td></tr>
  <tr><td>Item 7.</td><td>Management's Discussion and Analysis</td><td>20</td></tr>
</table>
<div>PART I</div>
<div><span>Item 1.</span><span>&#160;&#160;Business</span></div>
<div>We make phones. {FILLER}</div>
<div><span>Item 1A.</span> Risk Factors</div>
<div>Supply chains can break. {FILLER}</div>
<div>Item 1A</div>
<div>More risks after a page header. {FILLER}</div>
<div>PART II</div>
<div>Item 7. Management's Discussion and Analysis</div>
<div>Revenue grew. {FILLER}</div>
<div>17</div>
<div>SIGNATURES</div>
<div>Tim Cook</div>
</body></html>"""


def test_html_to_text_cleans_markup():
    text = html_to_text(FAKE_10K)
    assert "hidden XBRL data" not in text                    # ix:header removed
    assert "Item 1A. | Risk Factors | 5" in text             # table row on one line
    assert "Item 1. Business" in text                        # inline spans not split
    assert "\n17\n" not in text                              # page number dropped


def test_finds_real_sections_not_table_of_contents():
    sections = find_sections(html_to_text(FAKE_10K), "10-K")
    assert [(s.part, s.item) for s in sections] == [("I", "1"), ("I", "1A"), ("II", "7")]

    risk = sections[1]
    assert risk.title == "Risk Factors"
    assert risk.text.startswith("Item 1A. Risk Factors")
    assert "Supply chains can break." in risk.text
    # The bare "Item 1A" page header did not cut the section short.
    assert "More risks after a page header." in risk.text


def test_last_section_stops_at_signatures():
    mdna = find_sections(html_to_text(FAKE_10K), "10-K")[-1]
    assert "Revenue grew." in mdna.text
    assert "Tim Cook" not in mdna.text


def test_offsets_point_into_the_text():
    text = html_to_text(FAKE_10K)
    for s in find_sections(text, "10-K"):
        assert text[s.start:s.end].strip() == s.text


def test_missing_key_items():
    sections = find_sections(html_to_text(FAKE_10K), "10-K")
    assert missing_key_items(sections, "10-K") == ["Part II Item 7A", "Part II Item 8"]