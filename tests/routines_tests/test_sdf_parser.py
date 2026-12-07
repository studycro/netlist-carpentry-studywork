import pytest

from netlist_carpentry.routines.sdf.sdf_models import (
    ABSOLUTE,
    INCREMENTAL,
    DelayTriplet,
    SdfIoPathSpec,
)
from netlist_carpentry.routines.sdf.sdf_parser import parse_sdf, parse_sdf_file

FULL_FILE = """(DELAYFILE
 (SDFVERSION "4.0")
 (DESIGN "simple_test")
 (DATE "2026-10-19")
 (VENDOR "Example")
 (PROGRAM "NetlistCarpentry")
 (VERSION "1.0")
 (DIVIDER .)
 (VOLTAGE 1.0:1.0:1.0)
 (PROCESS "typical")
 (TEMPERATURE 25.0:25.0:25.0)
 (TIMESCALE 1ns)
 (CELL (CELLTYPE "AND2_X1") (INSTANCE top.and_inst)
  (DELAY (ABSOLUTE
   (IOPATH A OUT (0.10:0.12:0.15) (0.11:0.13:0.16))
   (IOPATH B OUT (0.09::0.14)))))
 (CELL (CELLTYPE "DFF_X1") (INSTANCE top.dff_inst)
  (DELAY (ABSOLUTE (IOPATH (posedge CLK) Q (0.08:0.10:0.13) (0.07:0.09:0.12))))
  (TIMINGCHECK
   (SETUP (posedge D) (posedge CLK) (0.03:0.04:0.05))
   (HOLD (posedge D) (posedge CLK) (0.01:0.02:0.03)))))
"""


def build(body: str, header: str = "") -> str:
    return f"(DELAYFILE {header} {body})"


def cell_block(delay: str, instance: str = "top.i", celltype: str = "X") -> str:
    return f'(CELL (CELLTYPE "{celltype}") (INSTANCE {instance}) {delay})'


def paths(delay: str, header: str = "") -> tuple[SdfIoPathSpec, ...]:
    return parse_sdf(build(cell_block(delay), header=header)).cells[0].iopaths


def one(delay: str, header: str = "") -> SdfIoPathSpec:
    found = paths(delay, header=header)
    assert len(found) == 1
    return found[0]


def test_parse_sdf_file_reads_the_file(tmp_path):
    path = tmp_path / "design.sdf"
    path.write_text(FULL_FILE, encoding="utf-8")
    assert parse_sdf_file(path) == parse_sdf(FULL_FILE)


def test_parse_sdf_file_accepts_a_string_path(tmp_path):
    path = tmp_path / "design.sdf"
    path.write_text(FULL_FILE, encoding="utf-8")
    assert parse_sdf_file(str(path)).header.design == "simple_test"


def test_a_missing_file_raises_oserror(tmp_path):
    with pytest.raises(OSError):
        parse_sdf_file(tmp_path / "nope.sdf")


def test_every_header_field_is_read():
    header = parse_sdf(FULL_FILE).header
    assert header.sdf_version == "4.0"
    assert header.design == "simple_test"
    assert header.date == "2026-10-19"
    assert header.vendor == "Example"
    assert header.program == "NetlistCarpentry"
    assert header.program_version == "1.0"
    assert header.process == "typical"
    assert header.voltage == DelayTriplet(1.0, 1.0, 1.0)
    assert header.temperature == DelayTriplet(25.0, 25.0, 25.0)


def test_version_is_the_program_version_not_the_sdf_version():
    header = parse_sdf(FULL_FILE).header
    assert (header.sdf_version, header.program_version) == ("4.0", "1.0")


def test_missing_header_entries_stay_none():
    header = parse_sdf(build(cell_block("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))"))).header
    assert all(value is None for value in vars(header).values())


def test_a_header_triplet_may_omit_the_typ_value():
    sdf = parse_sdf(
        build(cell_block("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))"), "(VOLTAGE 5.0::5.0)")
    )
    assert sdf.header.voltage == DelayTriplet(5.0, None, 5.0)


def test_process_stays_a_string_even_when_it_looks_like_a_triplet():
    sdf = parse_sdf(
        build(cell_block("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))"), '(PROCESS "1.0::1.0")')
    )
    assert sdf.header.process == "1.0::1.0"


@pytest.mark.parametrize("tag", ["VOLTAGE", "TEMPERATURE"])
def test_an_unreadable_header_triplet_names_its_field(tag):
    with pytest.raises(ValueError, match=f"Cannot read {tag} value 'abc'"):
        parse_sdf(build(cell_block("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))"), f"({tag} abc)"))


@pytest.mark.parametrize("divider", [".", "/"])
def test_the_divider_is_read(divider):
    sdf = parse_sdf(
        build(cell_block("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))"), f"(DIVIDER {divider})")
    )
    assert sdf.divider == divider


def test_the_divider_defaults_to_a_dot():
    assert parse_sdf(build(cell_block("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))"))).divider == "."


def test_the_instance_name_is_not_split():
    sdf = parse_sdf(
        build(
            cell_block("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))", instance="top/sub/i"),
            "(DIVIDER /)",
        )
    )
    assert sdf.cells[0].instance_name == "top/sub/i"


@pytest.mark.parametrize(
    ("written", "expected_text", "expected_seconds"),
    [
        ("1ns", "1ns", 1e-9),
        ("1ps", "1ps", 1e-12),
        ("1fs", "1fs", 1e-15),
        ("1us", "1us", 1e-6),
        ("1ms", "1ms", 1e-3),
        ("1s", "1s", 1.0),
        ("10ns", "10ns", 1e-8),
        ("100ps", "100ps", 1e-10),
        ("100 ps", "100ps", 1e-10),
        ("1 ns", "1ns", 1e-9),
        ("1NS", "1NS", 1e-9),
    ],
)
def test_the_timescale_is_read(written, expected_text, expected_seconds):
    sdf = parse_sdf(
        build(cell_block("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))"), f"(TIMESCALE {written})")
    )
    assert sdf.timescale == expected_text
    assert sdf.timescale_seconds == pytest.approx(expected_seconds)


def test_the_timescale_defaults_to_one_nanosecond():
    sdf = parse_sdf(build(cell_block("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))")))
    assert (sdf.timescale, sdf.timescale_seconds) == ("1ns", 1e-9)


@pytest.mark.parametrize("written", ["1kg", "ns", "abc", "1"])
def test_an_unknown_timescale_unit_raises(written):
    with pytest.raises(ValueError, match="Unknown TIMESCALE value"):
        parse_sdf(
            build(cell_block("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))"), f"(TIMESCALE {written})")
        )


def test_delay_values_stay_in_timescale_units():
    sdf = parse_sdf(
        build(cell_block("(DELAY (ABSOLUTE (IOPATH A Y (2.0))))"), "(TIMESCALE 1ps)")
    )
    rise = sdf.cells[0].iopaths[0].rise
    assert rise.typ == 2.0
    assert sdf.to_seconds(rise).typ == pytest.approx(2e-12)


def test_the_cell_header_is_read():
    cell = parse_sdf(FULL_FILE).cells[0]
    assert (cell.instance_name, cell.cell_type) == ("top.and_inst", "AND2_X1")


def test_every_cell_is_kept():
    assert [c.instance_name for c in parse_sdf(FULL_FILE).cells] == [
        "top.and_inst",
        "top.dff_inst",
    ]


def test_a_cell_without_an_instance_is_skipped():
    assert parse_sdf(build('(CELL (CELLTYPE "X"))')).cells == ()


def test_a_cell_without_a_celltype_is_kept():
    sdf = parse_sdf(build("(CELL (INSTANCE top.i) (DELAY (ABSOLUTE (IOPATH A Y (0.1)))))"))
    assert sdf.cells[0].cell_type is None


def test_a_cell_without_a_delay_block_is_kept_without_paths():
    sdf = parse_sdf(build('(CELL (CELLTYPE "X") (INSTANCE top.i))'))
    assert sdf.cells[0].iopaths == ()


def test_several_cell_blocks_for_one_instance_are_all_kept():
    sdf = parse_sdf(
        build(
            cell_block("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))")
            + cell_block("(DELAY (ABSOLUTE (IOPATH B Y (0.2))))")
        )
    )
    assert [[p.raw_src for p in c.iopaths] for c in sdf.cells] == [["A"], ["B"]]


def test_a_cell_may_carry_several_delay_blocks():
    found = paths("(DELAY (ABSOLUTE (IOPATH A Y (0.1)))) (DELAY (ABSOLUTE (IOPATH B Y (0.2))))")
    assert [p.raw_src for p in found] == ["A", "B"]


def test_the_port_names_are_kept_as_written():
    path = one("(DELAY (ABSOLUTE (IOPATH A OUT (0.1))))")
    assert (path.raw_src, path.raw_dst) == ("A", "OUT")


def test_without_an_edge_both_edges_are_none():
    path = one("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))")
    assert (path.src_edge, path.dst_edge) == (None, None)


@pytest.mark.parametrize("edge", ["posedge", "negedge", "01", "10", "0z", "z1", "1z", "z0"])
def test_a_source_edge_is_separated_from_the_port(edge):
    path = one(f"(DELAY (ABSOLUTE (IOPATH ({edge} CLK) Q (0.1))))")
    assert (path.raw_src, path.src_edge) == ("CLK", edge)


def test_a_destination_edge_is_separated_too():
    path = one("(DELAY (ABSOLUTE (IOPATH A (posedge Y) (0.1))))")
    assert (path.raw_dst, path.dst_edge) == ("Y", "posedge")


def test_a_bit_select_stays_part_of_the_port_name():
    path = one("(DELAY (ABSOLUTE (IOPATH (posedge CLK[0]) Q[1] (0.1))))")
    assert (path.raw_src, path.src_edge, path.raw_dst) == ("CLK[0]", "posedge", "Q[1]")


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("(0.10:0.12:0.15)", DelayTriplet(0.10, 0.12, 0.15)),
        ("(0.09::0.14)", DelayTriplet(0.09, None, 0.14)),
        ("(0.5)", DelayTriplet(0.5, 0.5, 0.5)),
        ("(-0.2:-0.1:0.0)", DelayTriplet(-0.2, -0.1, 0.0)),
        ("(1:2:3)", DelayTriplet(1.0, 2.0, 3.0)),
    ],
)
def test_a_delay_triplet_is_read(written, expected):
    assert one(f"(DELAY (ABSOLUTE (IOPATH A Y {written})))").rise == expected


def test_a_missing_typ_value_is_not_guessed():
    assert one("(DELAY (ABSOLUTE (IOPATH A Y (0.09::0.14))))").rise.typ is None


@pytest.mark.parametrize("count", [1, 2, 3, 6, 12])
def test_every_delay_value_is_kept(count):
    written = " ".join(f"({i / 100})" for i in range(1, count + 1))
    path = one(f"(DELAY (ABSOLUTE (IOPATH A Y {written})))")
    assert [value.typ for value in path.delays] == [
        pytest.approx(i / 100) for i in range(1, count + 1)
    ]


def test_rise_and_fall_are_the_first_two_values():
    path = one("(DELAY (ABSOLUTE (IOPATH A Y (0.10:0.12:0.15) (0.11:0.13:0.16))))")
    assert (path.rise.typ, path.fall.typ) == (0.12, 0.13)


def test_a_single_value_applies_to_rise_and_fall():
    path = one("(DELAY (ABSOLUTE (IOPATH A Y (0.1:0.2:0.3))))")
    assert path.rise == path.fall


def test_an_iopath_without_a_delay_value_raises():
    with pytest.raises(ValueError, match="A->Y carries no delay value"):
        parse_sdf(build(cell_block("(DELAY (ABSOLUTE (IOPATH A Y)))")))


def test_absolute_and_incremental_are_told_apart():
    found = paths(
        "(DELAY (ABSOLUTE (IOPATH A Y (0.1))) (INCREMENTAL (IOPATH B Y (0.2))))"
    )
    assert {p.raw_src: p.context.delay_type for p in found} == {
        "A": ABSOLUTE,
        "B": INCREMENTAL,
    }


def test_incremental_is_flagged():
    path = one("(DELAY (INCREMENTAL (IOPATH A Y (0.1))))")
    assert path.context.is_incremental is True


def test_absolute_is_not_flagged_as_incremental():
    path = one("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))")
    assert path.context.is_incremental is False


def test_pathpulse_is_skipped_and_not_read_as_absolute():
    found = paths("(DELAY (PATHPULSE A Y (0.01)) (ABSOLUTE (IOPATH A Y (0.1))))")
    assert [(p.raw_src, p.context.delay_type) for p in found] == [("A", ABSOLUTE)]


def test_an_unknown_delay_section_yields_no_paths():
    assert paths("(DELAY (SOMETHINGELSE (IOPATH A Y (0.1))))") == ()


def test_an_unknown_wrapper_inside_a_section_yields_no_paths():
    assert paths("(DELAY (ABSOLUTE (WRAPPER (IOPATH A Y (0.1)))))") == ()


def test_an_unconditional_path_has_no_condition():
    context = one("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))").context
    assert context.condition is None
    assert context.is_condelse is False
    assert context.is_conditional is False


def test_a_simple_condition_is_kept():
    context = one("(DELAY (ABSOLUTE (COND b_is_one (IOPATH A Y (0.9)))))").context
    assert context.condition == "b_is_one"
    assert context.is_conditional is True


def test_a_nested_condition_expression_is_kept_as_text():
    context = one("(DELAY (ABSOLUTE (COND (EQ B 1'b1) (IOPATH A Y (0.9)))))").context
    assert context.condition == "(EQ B 1'b1)"


def test_condelse_is_marked_without_a_condition():
    context = one("(DELAY (ABSOLUTE (CONDELSE (IOPATH A Y (0.7)))))").context
    assert context.is_condelse is True
    assert context.condition is None
    assert context.is_conditional is True


def test_several_paths_in_one_condition_share_it():
    found = paths("(DELAY (ABSOLUTE (COND c1 (IOPATH A Y (0.9)) (IOPATH B Y (0.8)))))")
    assert [p.context.condition for p in found] == ["c1", "c1"]


def test_a_condition_inside_incremental_keeps_both():
    context = one("(DELAY (INCREMENTAL (COND c2 (IOPATH A Y (0.1)))))").context
    assert (context.delay_type, context.condition) == (INCREMENTAL, "c2")


def test_conditional_and_plain_paths_live_side_by_side():
    found = paths(
        "(DELAY (ABSOLUTE"
        " (COND c1 (IOPATH A Y (0.9)))"
        " (CONDELSE (IOPATH A Y (0.7)))"
        " (IOPATH (posedge A) Y (0.3))"
        " (IOPATH (negedge A) Y (0.4))))"
    )
    assert [(p.src_edge, p.context.condition, p.context.is_condelse) for p in found] == [
        (None, "c1", False),
        (None, None, True),
        ("posedge", None, False),
        ("negedge", None, False),
    ]


def test_a_condition_without_an_iopath_yields_no_paths():
    assert paths("(DELAY (ABSOLUTE (COND c1 (SOMETHING X))))") == ()


def test_without_retain_the_tuple_is_empty():
    assert one("(DELAY (ABSOLUTE (IOPATH A Y (0.1))))").retain == ()


def test_retain_does_not_shift_the_delay_values():
    path = one("(DELAY (ABSOLUTE (IOPATH A Y (RETAIN (0.05)) (0.2:0.3:0.4) (0.5))))")
    assert [value.typ for value in path.retain] == [0.05]
    assert (path.rise.typ, path.fall.typ) == (0.3, 0.5)


def test_retain_may_carry_several_values():
    path = one("(DELAY (ABSOLUTE (IOPATH A Y (RETAIN (0.05) (0.06) (0.07)) (0.2))))")
    assert [value.typ for value in path.retain] == [0.05, 0.06, 0.07]


def test_a_retain_value_may_be_a_triplet():
    path = one("(DELAY (ABSOLUTE (IOPATH A Y (RETAIN (0.1:0.2:0.3)) (0.4))))")
    assert path.retain[0] == DelayTriplet(0.1, 0.2, 0.3)


def test_retain_works_inside_cond():
    path = one("(DELAY (ABSOLUTE (COND c1 (IOPATH A Y (RETAIN (0.01)) (0.9)))))")
    assert (path.context.condition, path.retain[0].typ, path.rise.typ) == ("c1", 0.01, 0.9)


def test_retain_works_inside_condelse():
    path = one("(DELAY (ABSOLUTE (CONDELSE (IOPATH A Y (RETAIN (0.02)) (0.8)))))")
    assert (path.context.is_condelse, path.retain[0].typ, path.rise.typ) == (True, 0.02, 0.8)


def test_timingcheck_does_not_disturb_the_cell():
    cell = parse_sdf(FULL_FILE).cells[1]
    assert cell.instance_name == "top.dff_inst"
    assert len(cell.iopaths) == 1


def test_interconnect_does_not_become_an_iopath():
    sdf = parse_sdf(
        build('(CELL (CELLTYPE "net") (INSTANCE top) (DELAY (ABSOLUTE (INTERCONNECT a/Y b/D (0.02)))))')
    )
    assert sdf.cells[0].iopaths == ()


def test_a_bare_atom_inside_a_cell_is_ignored():
    sdf = parse_sdf(
        build('(CELL (CELLTYPE "X") (INSTANCE top.i) BARE (DELAY (ABSOLUTE (IOPATH A Y (0.1)))))')
    )
    assert [p.raw_src for p in sdf.cells[0].iopaths] == ["A"]


def test_an_empty_block_inside_a_cell_is_ignored():
    sdf = parse_sdf(
        build('(CELL (CELLTYPE "X") (INSTANCE top.i) () (DELAY (ABSOLUTE (IOPATH A Y (0.1)))))')
    )
    assert [p.raw_src for p in sdf.cells[0].iopaths] == ["A"]


@pytest.mark.parametrize("junk", ["BARE", "()"])
def test_a_bare_entry_inside_a_delay_block_is_ignored(junk):
    assert [p.raw_src for p in paths(f"(DELAY {junk} (ABSOLUTE (IOPATH A Y (0.1))))")] == ["A"]


@pytest.mark.parametrize("junk", ["BARE", "()"])
def test_a_bare_entry_inside_a_delay_section_is_ignored(junk):
    assert [p.raw_src for p in paths(f"(DELAY (ABSOLUTE {junk} (IOPATH A Y (0.1))))")] == ["A"]


def test_a_bare_entry_at_the_top_level_is_ignored():
    sdf = parse_sdf(f"(DELAYFILE BARE {cell_block('(DELAY (ABSOLUTE (IOPATH A Y (0.1))))')})")
    assert len(sdf.cells) == 1


def test_a_missing_delayfile_block_raises():
    with pytest.raises(ValueError, match="DELAYFILE block is missing"):
        parse_sdf("(NOTADELAYFILE)")


def test_empty_text_raises():
    with pytest.raises(ValueError, match="DELAYFILE block is missing"):
        parse_sdf("")


def test_a_bare_atom_raises():
    with pytest.raises(ValueError, match="DELAYFILE block is missing"):
        parse_sdf("DELAYFILE")


@pytest.mark.parametrize("text", ["(DELAYFILE", "(DELAYFILE (CELL"])
def test_a_missing_closing_parenthesis_raises(text):
    with pytest.raises(ValueError, match=r"missing '\)'"):
        parse_sdf(text)


def test_a_surplus_closing_parenthesis_raises():
    with pytest.raises(ValueError, match=r"unexpected '\)'"):
        parse_sdf("(DELAYFILE))")


def test_comments_and_line_breaks_do_not_change_the_result():
    commented = """(DELAYFILE // header
 (DIVIDER .)   /* the usual one */
 (CELL (CELLTYPE "X") (INSTANCE top.i)
  (DELAY (ABSOLUTE (IOPATH A Y (0.1))))))"""
    plain = '(DELAYFILE (DIVIDER .) (CELL (CELLTYPE "X") (INSTANCE top.i) (DELAY (ABSOLUTE (IOPATH A Y (0.1))))))'
    assert parse_sdf(commented) == parse_sdf(plain)


def test_parsing_is_repeatable():
    assert parse_sdf(FULL_FILE) == parse_sdf(FULL_FILE)