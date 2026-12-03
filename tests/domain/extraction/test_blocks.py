from case_chronology.domain.extraction.blocks import (
    is_email,
    normalise,
    record_fields,
    split_blocks,
    split_sentences,
)


def test_normalise_keeps_line_count_and_strips() -> None:
    text = "**Date:** 5 Feb   \n__bold__ text\n\nlast"
    out = normalise(text)
    assert out == "Date: 5 Feb\nbold text\n\nlast"
    assert out.count("\n") == text.count("\n")


def test_record_paragraph_heading_blocks_with_line_numbers() -> None:
    text = (
        "# Title\n\nFrom: a\nTo: b\nSubject: s\n\n"
        "Hello there.\nSecond line.\n\n- item one\n- item two"
    )
    blocks = split_blocks(text)
    assert [(b.kind, b.start_line, b.end_line) for b in blocks] == [
        ("heading", 1, 1),
        ("record", 3, 5),
        ("paragraph", 7, 8),
        ("paragraph", 10, 11),  # list items stay together
    ]


def test_single_label_line_is_prose() -> None:
    (b,) = split_blocks("Note: this is just one line\nand more prose")
    assert b.kind == "paragraph"


def test_record_inside_a_run_without_blank_lines() -> None:
    text = "Title line\nStatus: EXECUTED\nAmount: GBP 5\nSome prose after."
    assert [(b.kind, b.start_line, b.end_line) for b in split_blocks(text)] == [
        ("paragraph", 1, 1),
        ("record", 2, 3),
        ("paragraph", 4, 4),
    ]


def test_indented_record_lines_and_fields() -> None:
    (b,) = split_blocks("  Payee:   Kestrel\n  Amount:   GBP 5")
    assert b.kind == "record"
    assert record_fields(b) == [("Payee", "Kestrel", 1), ("Amount", "GBP 5", 2)]


def test_is_email() -> None:
    assert is_email(split_blocks("From: a\nTo: b\n\nbody"))
    assert is_email(split_blocks("From: a\nSubject: s\n\nbody"))
    assert not is_email(split_blocks("# Memo\n\nFrom: a\nTo: b\n\nbody"))  # heading first = memo
    assert not is_email(split_blocks("From: a\nDate: x\n\nbody"))
    assert not is_email([])


def test_sentences_do_not_split_on_abbreviations() -> None:
    para = (
        "Mr. Feld met Ms. Raman at Kestrel Ltd. on 5 June 2024. The meeting ended at 4.15 p.m. "
        "Then M. Feld left. 7. I processed it, c. 21 March. Done."
    )
    pieces = [para[s:e] for s, e in split_sentences(para)]
    assert pieces == [
        "Mr. Feld met Ms. Raman at Kestrel Ltd. on 5 June 2024.",
        "The meeting ended at 4.15 p.m. Then M. Feld left.",
        "7. I processed it, c. 21 March.",
        "Done.",
    ]


def test_list_items_are_separate_sentences() -> None:
    para = "- first item\n- second item"
    assert [para[s:e] for s, e in split_sentences(para)] == ["- first item", "- second item"]
