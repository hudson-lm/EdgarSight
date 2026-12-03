from finrag.evaluation.review import read_review


def test_review_sheet_is_counted(tmp_path):
    path = tmp_path / "review.csv"
    path.write_text(
        "id,kind,question,answer,sources,faithful,notes\n"
        "q1,text,A?,a,s,y,\n"
        "q2,text,B?,b,s,N,said shipped but source says expects to ship\n"
        "q3,text,C?,c,s,,\n",
        encoding="utf-8-sig",
    )
    result = read_review(path)
    assert result.faithful == 1
    assert result.checked == 2
    assert result.skipped == 1
    assert result.unfaithful == ["q2: said shipped but source says expects to ship"]