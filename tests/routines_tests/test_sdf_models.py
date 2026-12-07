from dataclasses import FrozenInstanceError

import pytest

from netlist_carpentry.routines.sdf.sdf_models import (
    ABSOLUTE,
    DEFAULT_TIMESCALE,
    DEFAULT_TIMESCALE_SECONDS,
    INCREMENTAL,
    DelayContext,
    DelayTriplet,
    SdfCell,
    SdfDelayFile,
    SdfHeader,
    SdfIoPathSpec,
)

ONE = DelayTriplet(1.0, 2.0, 3.0)


def spec(**kwargs) -> SdfIoPathSpec:
    return SdfIoPathSpec(**{"raw_src": "A", "raw_dst": "Y", "delays": (ONE,), **kwargs})


def test_fields_are_named_in_sdf_order():
    assert DelayTriplet._fields == ("min", "typ", "max")


def test_to_list():
    assert ONE.to_list() == [1.0, 2.0, 3.0]


def test_to_list_keeps_missing_values():
    assert DelayTriplet(1.0, None, 3.0).to_list() == [1.0, None, 3.0]


def test_from_list():
    assert DelayTriplet.from_list([1.0, 2.0, 3.0]) == ONE


def test_from_list_round_trips():
    assert DelayTriplet.from_list(ONE.to_list()) == ONE


@pytest.mark.parametrize("values", [[], [1.0], [1.0, 2.0], [1.0, 2.0, 3.0, 4.0]])
def test_from_list_rejects_a_wrong_length(values):
    with pytest.raises(ValueError, match="3 values"):
        DelayTriplet.from_list(values)


def test_it_behaves_like_a_tuple():
    low, typical, high = ONE
    assert (low, typical, high) == (1.0, 2.0, 3.0)
    assert ONE[1] == 2.0


def test_defaults():
    sdf = SdfDelayFile()
    assert sdf.divider == "."
    assert sdf.cells == ()
    assert sdf.timescale == DEFAULT_TIMESCALE
    assert sdf.timescale_seconds == DEFAULT_TIMESCALE_SECONDS
    assert sdf.header == SdfHeader()


def test_the_default_timescale_is_one_nanosecond():
    assert (DEFAULT_TIMESCALE, DEFAULT_TIMESCALE_SECONDS) == ("1ns", 1e-9)


def test_to_seconds_scales_every_value():
    sdf = SdfDelayFile(timescale="1ps", timescale_seconds=1e-12)
    assert sdf.to_seconds(ONE) == pytest.approx((1e-12, 2e-12, 3e-12))


def test_to_seconds_keeps_missing_values():
    sdf = SdfDelayFile(timescale="1ps", timescale_seconds=1e-12)
    assert sdf.to_seconds(DelayTriplet(1.0, None, 3.0)).typ is None


def test_to_seconds_with_the_default_timescale():
    assert SdfDelayFile().to_seconds(DelayTriplet(1.0, 1.0, 1.0)).typ == pytest.approx(1e-9)


def test_every_header_field_defaults_to_none():
    assert all(value is None for value in vars(SdfHeader()).values())


def test_headers_compare_by_value():
    assert SdfHeader(process="typical") == SdfHeader(process="typical")
    assert SdfHeader(process="typical") != SdfHeader(process="slow")


def test_cell_defaults():
    cell = SdfCell(instance_name="top.i")
    assert (cell.cell_type, cell.iopaths) == (None, ())


def test_context_defaults_to_absolute_and_unconditional():
    context = DelayContext()
    assert context.delay_type == ABSOLUTE
    assert context.condition is None
    assert context.is_condelse is False
    assert context.is_conditional is False
    assert context.is_incremental is False


@pytest.mark.parametrize(
    ("delay_type", "expected"),
    [(ABSOLUTE, False), (INCREMENTAL, True)],
)
def test_is_incremental(delay_type, expected):
    assert DelayContext(delay_type=delay_type).is_incremental is expected


@pytest.mark.parametrize(
    ("condition", "is_condelse", "expected"),
    [
        (None, False, False),
        ("c1", False, True),
        (None, True, True),
        ("c1", True, True),
    ],
)
def test_is_conditional(condition, is_condelse, expected):
    context = DelayContext(condition=condition, is_condelse=is_condelse)
    assert context.is_conditional is expected


def test_spec_defaults():
    path = spec()
    assert path.src_edge is None
    assert path.dst_edge is None
    assert path.retain == ()
    assert path.context == DelayContext()


def test_rise_is_the_first_value():
    second = DelayTriplet(4.0, 5.0, 6.0)
    assert spec(delays=(ONE, second)).rise == ONE


def test_fall_is_the_second_value():
    second = DelayTriplet(4.0, 5.0, 6.0)
    assert spec(delays=(ONE, second)).fall == second


def test_a_single_value_applies_to_rise_and_fall():
    path = spec(delays=(ONE,))
    assert path.rise == path.fall == ONE


def test_further_values_do_not_change_rise_and_fall():
    values = tuple(DelayTriplet(float(i), float(i), float(i)) for i in range(6))
    path = spec(delays=values)
    assert (path.rise, path.fall) == (values[0], values[1])
    assert len(path.delays) == 6


def test_a_spec_without_a_delay_value_is_rejected():
    with pytest.raises(ValueError, match="no delay value"):
        spec(delays=())


def test_the_error_names_the_ports():
    with pytest.raises(ValueError, match="CLK->Q"):
        SdfIoPathSpec(raw_src="CLK", raw_dst="Q", delays=())

@pytest.mark.parametrize(
    ("obj", "field"),
    [
        (SdfDelayFile(), "divider"),
        (SdfHeader(), "process"),
        (SdfCell(instance_name="top.i"), "cell_type"),
        (DelayContext(), "condition"),
    ],
)
def test_the_models_are_frozen(obj, field):
    with pytest.raises(FrozenInstanceError):
        setattr(obj, field, "x")


def test_a_spec_is_frozen_too():
    with pytest.raises(FrozenInstanceError):
        setattr(spec(), "raw_dst", "Z")