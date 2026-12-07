import pytest

from netlist_carpentry.routines.sdf.sdf_tokenizer import (
    find_tagged,
    has_tag,
    parse_tokens,
    stringify,
    tokenize,
)


def test_parentheses_and_atoms_become_tokens():
    assert tokenize("(A B)") == ["(", "A", "B", ")"]


def test_whitespace_is_dropped():
    assert tokenize("  (A\n\tB)  ") == ["(", "A", "B", ")"]


def test_line_comment_is_dropped():
    assert tokenize("(A) // trailing\n(B)") == ["(", "A", ")", "(", "B", ")"]


def test_block_comment_is_dropped():
    assert tokenize("(A /* in\nbetween */ B)") == ["(", "A", "B", ")"]


def test_quotes_are_stripped_from_strings():
    assert tokenize('(CELLTYPE "AND2_X1")') == ["(", "CELLTYPE", "AND2_X1", ")"]


def test_a_string_may_contain_spaces():
    assert tokenize('(VENDOR "Some Vendor, Inc.")') == ["(", "VENDOR", "Some Vendor, Inc.", ")"]


def test_an_empty_string_becomes_an_empty_token():
    assert tokenize('(DESIGN "")') == ["(", "DESIGN", "", ")"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0.10:0.12:0.15", ["0.10:0.12:0.15"]),
        ("A[0]", ["A[0]"]),
        ("top/sub/inst", ["top/sub/inst"]),
        ("1'b1", ["1'b1"]),
        ("-0.5", ["-0.5"]),
    ],
)
def test_an_atom_is_not_split_further(text, expected):
    assert tokenize(text) == expected


def test_an_escaped_identifier_stays_one_token():
    assert tokenize(r"(IOPATH \CLK[0] Q)") == ["(", "IOPATH", r"\CLK[0]", "Q", ")"]


def test_empty_text_yields_no_tokens():
    assert tokenize("") == []


def test_a_flat_list_is_nested_once():
    assert parse_tokens(tokenize("(A B)")) == [["A", "B"]]


def test_nesting_is_preserved():
    assert parse_tokens(tokenize("(A (B C) D)")) == [["A", ["B", "C"], "D"]]


def test_several_top_level_blocks_are_kept():
    assert parse_tokens(tokenize("(A) (B)")) == [["A"], ["B"]]


def test_an_empty_block_becomes_an_empty_list():
    assert parse_tokens(tokenize("(A ())")) == [["A", []]]


def test_deep_nesting():
    assert parse_tokens(tokenize("(A (B (C (D))))")) == [["A", ["B", ["C", ["D"]]]]]


def test_no_tokens_yield_an_empty_result():
    assert parse_tokens([]) == []


@pytest.mark.parametrize("text", ["(A", "((A)", "(A (B)"])
def test_a_missing_closing_parenthesis_raises(text):
    with pytest.raises(ValueError, match=r"missing '\)'"):
        parse_tokens(tokenize(text))


@pytest.mark.parametrize("text", [")", "(A))", "(A) )"])
def test_an_unexpected_closing_parenthesis_raises(text):
    with pytest.raises(ValueError, match=r"unexpected '\)'"):
        parse_tokens(tokenize(text))


@pytest.mark.parametrize(
    ("node", "tag", "expected"),
    [
        (["CELL", "x"], "CELL", True),
        (["CELL"], "CELL", True),
        (["CELL", "x"], "DELAY", False),
        ([], "CELL", False),
        ("CELL", "CELL", False),
        (None, "CELL", False),
        ([["CELL"]], "CELL", False),
    ],
)
def test_has_tag(node, tag, expected):
    assert has_tag(node, tag) is expected


def test_find_tagged_returns_the_whole_entry():
    root = ["ROOT", ["X", "1"], ["Y", "2"]]
    assert find_tagged(root, "Y") == ["Y", "2"]


def test_find_tagged_returns_none_when_absent():
    assert find_tagged(["ROOT", ["X", "1"]], "Y") is None


def test_find_tagged_returns_the_first_match():
    root = ["ROOT", ["X", "1"], ["X", "2"]]
    assert find_tagged(root, "X") == ["X", "1"]


def test_find_tagged_ignores_the_first_element():
    assert find_tagged(["X", ["Y", "1"]], "X") is None


def test_find_tagged_does_not_descend():
    root = ["ROOT", ["OUTER", ["INNER", "1"]]]
    assert find_tagged(root, "INNER") is None


@pytest.mark.parametrize(
    ("node", "expected"),
    [
        ("A", "A"),
        (["A"], "(A)"),
        (["EQ", "B", "1'b1"], "(EQ B 1'b1)"),
        (["AND", ["EQ", "A", "1"], ["EQ", "B", "0"]], "(AND (EQ A 1) (EQ B 0))"),
        ([], "()"),
    ],
)
def test_stringify(node, expected):
    assert stringify(node) == expected


def test_stringify_round_trips_through_the_parser():
    text = "(AND (EQ A 1) (EQ B 0))"
    assert stringify(parse_tokens(tokenize(text))[0]) == text