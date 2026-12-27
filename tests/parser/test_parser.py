# SPDX-License-Identifier: Apache-2.0
import pytest
from tests.helpers import (
    get_test_path,
    make_aggregate_test_header,
    make_scalar_header,
    make_window_test_header,
    parse_string,
)
from tests.parser import ParseError, parse_one_file
from tests.parser.nodes import AggregateArgument, CaseLiteral, FuncCallArg


def test_parse_basic_example():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_arithmetic")
    tests = """# 'Basic examples without any special cases'
add(120::i8, 5::i8) = 125::i8
add(100::i16, 100::i16) = 200::i16
add(1::i8?, 2::i8?) = 3::i8?

# Overflow examples demonstrating overflow behavior
add(120::i8, 10::i8) [overflow:ERROR] = <!ERROR>
"""

    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 4


def test_parse_func_call_arg():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_arithmetic")
    tests = """# associativity
add(1::i32, add(2::i32, 3::i32)) = add(add(1::i32, 2::i32), 3::i32)
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    tc = test_file.testcases[0]
    assert tc.func_name == "add"
    assert tc.args[0] == CaseLiteral("1", "i32")
    assert tc.args[1] == FuncCallArg(
        func_name="add",
        args=[CaseLiteral("2", "i32"), CaseLiteral("3", "i32")],
    )
    assert tc.result == FuncCallArg(
        func_name="add",
        args=[
            FuncCallArg(
                func_name="add",
                args=[CaseLiteral("1", "i32"), CaseLiteral("2", "i32")],
            ),
            CaseLiteral("3", "i32"),
        ],
    )


def test_parse_date_time_example():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_datetime")
    tests = """# timestamp examples using the precision_timestamp type
lt(2016-12-31T13:30:15::pts<6>, 2017-12-31T13:30:15::pts<6>) = true::bool
"""

    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].func_name == "lt"
    assert (
        test_file.testcases[0].base_uri == "extension:io.substrait:functions_datetime"
    )
    assert (
        test_file.testcases[0].group.name
        == "timestamp examples using the precision_timestamp type"
    )
    assert test_file.testcases[0].result == CaseLiteral("true", "bool")
    assert test_file.testcases[0].args[0] == CaseLiteral(
        "2016-12-31T13:30:15", "pts<6>"
    )
    assert test_file.testcases[0].args[1] == CaseLiteral(
        "2017-12-31T13:30:15", "pts<6>"
    )


def test_parse_decimal_example():
    header = make_scalar_header(
        "v1.0", "extension:io.substrait:functions_arithmetic_decimal"
    )
    tests = """# basic
power(8::dec<38,0>, 2::dec<38, 0>) = 64::fp64
power(1.0::dec<38, 0>, -1.0::dec<38, 0>) = 1.0::fp64
power(-1::dec, 0.5::dec<38,1>) [complex_number_result:NAN] = nan::fp64
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 3
    assert test_file.testcases[0].func_name == "power"
    assert (
        test_file.testcases[0].base_uri
        == "extension:io.substrait:functions_arithmetic_decimal"
    )
    assert test_file.testcases[0].group.name == "basic"
    assert test_file.testcases[0].result == CaseLiteral("64", "fp64")
    assert test_file.testcases[0].args[0] == CaseLiteral("8", "dec<38,0>")
    assert test_file.testcases[0].args[1] == CaseLiteral("2", "dec<38,0>")


def test_parse_decimal_example_with_nan():
    header = make_scalar_header(
        "v1.0", "extension:io.substrait:functions_arithmetic_decimal"
    )
    tests = """# basic
power(-1::dec, 0.5::dec<38,1>) [complex_number_result:NAN] = nan::fp64
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].func_name == "power"
    assert (
        test_file.testcases[0].base_uri
        == "extension:io.substrait:functions_arithmetic_decimal"
    )
    assert test_file.testcases[0].group.name == "basic"
    assert test_file.testcases[0].result == CaseLiteral("nan", "fp64")
    assert test_file.testcases[0].args[0] == CaseLiteral("-1", "dec")
    assert test_file.testcases[0].args[1] == CaseLiteral("0.5", "dec<38,1>")


def test_parse_string_example():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_string")
    tests = """# basic
concat('abc'::str, 'def'::str) = 'abcdef'::str
regexp_string_split('HHHelloooo'::str, 'Hel+'::str) = ['HH', 'oooo']::List<str>
octet_length('à'::str) = 2::i64
octet_length('😄'::str) = 4::i64
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 4
    assert test_file.testcases[0].func_name == "concat"
    assert test_file.testcases[0].base_uri == "extension:io.substrait:functions_string"
    assert test_file.testcases[0].group.name == "basic"
    assert test_file.testcases[0].result == CaseLiteral("'abcdef'", "str")

    assert test_file.testcases[1].func_name == "regexp_string_split"
    assert test_file.testcases[1].base_uri == "extension:io.substrait:functions_string"
    assert test_file.testcases[1].group.name == "basic"
    assert test_file.testcases[1].result == CaseLiteral(["'HH'", "'oooo'"], "List<str>")
    assert test_file.testcases[1].args[0] == CaseLiteral("'HHHelloooo'", "str")
    assert test_file.testcases[1].args[1] == CaseLiteral("'Hel+'", "str")

    assert test_file.testcases[2].func_name == "octet_length"
    assert test_file.testcases[2].base_uri == "extension:io.substrait:functions_string"
    assert test_file.testcases[2].group.name == "basic"
    assert test_file.testcases[2].result == CaseLiteral("2", "i64")
    assert test_file.testcases[2].args[0] == CaseLiteral("'à'", "str")

    assert test_file.testcases[3].func_name == "octet_length"
    assert test_file.testcases[3].base_uri == "extension:io.substrait:functions_string"
    assert test_file.testcases[3].group.name == "basic"
    assert test_file.testcases[3].result == CaseLiteral("4", "i64")
    assert test_file.testcases[3].args[0] == CaseLiteral("'😄'", "str")


def test_parse_type_shaped_string_literals():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_string")
    tests = """# basic
identity('2020-05-10'::str) = '2020-05-10'::str
identity('12:00:00'::str) = '12:00:00'::str
identity('2020-05-10T01:02:03'::str) = '2020-05-10T01:02:03'::str
identity('2020-05-10T01:02:03.123'::str) = '2020-05-10T01:02:03.123'::str
identity('2020-05-10T01:02:03+01:00'::str) = '2020-05-10T01:02:03+01:00'::str
identity('2020-05-10T01:02:03Z'::str) = '2020-05-10T01:02:03Z'::str
identity('P1Y'::str) = 'P1Y'::str
identity('P1D'::str) = 'P1D'::str
identity('P1Y2M3DT4H5M6S'::str) = 'P1Y2M3DT4H5M6S'::str
"""

    test_file = parse_string(header + tests)

    values = [
        "'2020-05-10'",
        "'12:00:00'",
        "'2020-05-10T01:02:03'",
        "'2020-05-10T01:02:03.123'",
        "'2020-05-10T01:02:03+01:00'",
        "'2020-05-10T01:02:03Z'",
        "'P1Y'",
        "'P1D'",
        "'P1Y2M3DT4H5M6S'",
    ]
    assert len(test_file.testcases) == len(values)
    for test_case, value in zip(test_file.testcases, values, strict=True):
        assert test_case.args[0] == CaseLiteral(value, "str")
        assert test_case.result == CaseLiteral(value, "str")


def test_parse_string_list_example():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_string")
    tests = """# basic
some_func('abc'::str, 'def'::str) = [1, 2, 3, 4, 5, 6]::List<i8>
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].func_name == "some_func"
    assert test_file.testcases[0].base_uri == "extension:io.substrait:functions_string"
    assert test_file.testcases[0].group.name == "basic"
    assert test_file.testcases[0].result == CaseLiteral(
        ["1", "2", "3", "4", "5", "6"], "List<i8>"
    )
    assert test_file.testcases[0].args[0] == CaseLiteral("'abc'", "str")
    assert test_file.testcases[0].args[1] == CaseLiteral("'def'", "str")


def test_parse_nested_list_example():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_string")
    tests = """# basic
some_func([[1, 2], [3, 4]]::List<List<i32>>) = [[5, 6]]::List<List<i32>>
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].args[0] == CaseLiteral(
        [["1", "2"], ["3", "4"]], "List<List<i32>>"
    )
    assert test_file.testcases[0].result == CaseLiteral([["5", "6"]], "List<List<i32>>")


def test_parse_triply_nested_list_example():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_string")
    tests = """# basic
some_func([[[1, 2], [3, 4]], [[5, 6]]]::List<List<List<i32>>>) = [[[7]]]::List<List<List<i32>>>
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].args[0] == CaseLiteral(
        [[["1", "2"], ["3", "4"]], [["5", "6"]]], "List<List<List<i32>>>"
    )
    assert test_file.testcases[0].result == CaseLiteral(
        [[["7"]]], "List<List<List<i32>>>"
    )


def test_parse_null_list_arg():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_string")
    tests = """# basic
some_func(null::List?<i32>) = null::List?<i32>
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].args[0] == CaseLiteral(
        None, "list?<i32>", nullable=True
    )
    assert test_file.testcases[0].result == CaseLiteral(
        None, "list?<i32>", nullable=True
    )


def test_parse_struct_example():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_string")
    tests = """# basic
some_func((1, 'abc', true)::struct<i32, str, bool>) = (2, 'def')::struct<i32, str>
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].args[0] == CaseLiteral(
        ["1", "'abc'", "true"], "struct<i32,str,bool>"
    )
    assert test_file.testcases[0].result == CaseLiteral(
        ["2", "'def'"], "struct<i32,str>"
    )


def test_parse_empty_struct_example():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_string")
    tests = """# basic
some_func(()::struct<>) = ()::struct<>
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].args[0] == CaseLiteral([], "struct<>")
    assert test_file.testcases[0].result == CaseLiteral([], "struct<>")


def test_parse_map_example():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_string")
    tests = """# basic
some_func({'a': 1, 'b': 2}::map<str, i32>) = {}::map<str, i32>
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].args[0] == CaseLiteral(
        [
            {"key": "'a'", "value": "1"},
            {"key": "'b'", "value": "2"},
        ],
        "map<str,i32>",
    )
    assert test_file.testcases[0].result == CaseLiteral([], "map<str,i32>")


def test_parse_nested_complex_literals():
    header = make_scalar_header("v1.0", "extension:io.substrait:functions_string")
    tests = """# basic
some_func(([1, 2], {'x': (3, null)})::struct<list<i32>, map<str, struct<i32, str?>>>) = null::map?<str, i32>
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].args[0] == CaseLiteral(
        [
            ["1", "2"],
            [{"key": "'x'", "value": ["3", "null"]}],
        ],
        "struct<list<i32>,map<str,struct<i32,str?>>>",
    )
    assert test_file.testcases[0].result == CaseLiteral(
        None, "map?<str,i32>", nullable=True
    )


def test_parse_user_defined_type_literal():
    header = make_scalar_header("v1.0", "extension:org.example:extension_types")
    tests = """# basic
some_func((4, 2)::u!point) = (1, 1)::u!point
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].args[0] == CaseLiteral(["4", "2"], "u!point")
    assert test_file.testcases[0].result == CaseLiteral(["1", "1"], "u!point")


def test_parse_nullable_user_defined_type_literal():
    header = make_scalar_header("v1.0", "extension:org.example:extension_types")
    tests = """# basic
some_func((4, 2)::u!point?) = (1, 1)::u!point?
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].args[0] == CaseLiteral(
        ["4", "2"], "u!point?", nullable=True
    )
    assert test_file.testcases[0].result == CaseLiteral(
        ["1", "1"], "u!point?", nullable=True
    )


def test_parse_nested_user_defined_type_literal():
    header = make_scalar_header("v1.0", "extension:org.example:extension_types")
    tests = """# basic
some_func(((4, 2), (1, 1))::u!line) = ((0, 0), (3, 3))::u!line
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].args[0] == CaseLiteral(
        [["4", "2"], ["1", "1"]], "u!line"
    )
    assert test_file.testcases[0].result == CaseLiteral(
        [["0", "0"], ["3", "3"]], "u!line"
    )


def test_parse_aggregate_func_test():
    header = make_aggregate_test_header(
        "v1.0", "extension:io.substrait:functions_arithmetic"
    )
    tests = """# basic
avg((1,2,3)::fp32) = 2::fp64
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1


def test_parse_aggregate_func_test_compact():
    header = make_aggregate_test_header(
        "v1.0", "extension:io.substrait:functions_arithmetic"
    )
    tests = """# basic
((20, 20), (-3, -3), (1, 1), (10,10), (5,5)) corr(col0::fp32, col1::fp32) = 1::fp64
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1


def test_parse_aggregate_func_test_multiple_args():
    header = make_aggregate_test_header(
        "v1.0", "extension:io.substrait:functions_arithmetic"
    )
    tests = """# basic
DEFINE t1(fp32, fp32) = ((20, 20), (-3, -3), (1, 1), (10,10), (5,5))
corr(t1.col0, t1.col1) = 1::fp64
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1


def test_parse_aggregate_func_test_compact_mixed_args():
    header = make_aggregate_test_header(
        "v1.0", "extension:io.substrait:functions_arithmetic"
    )
    tests = """# basic
((20), (-3), (1), (10)) LIST_AGG(col0::fp32, ','::string) = 1::fp64
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1


def test_parse_aggregate_func_test_compact_string_agg():
    header = make_aggregate_test_header(
        "v1.0", "extension:io.substrait:functions_arithmetic"
    )
    tests = """# basic
(('ant'), ('bat'), ('cat')) string_agg(col0::str, ','::str) = 1::fp64
(('ant'), ('bat'), ('cat')) string_agg(col0::string, ','::string) = 1::fp64
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 2


def test_parse_aggregate_func_max():
    header = make_aggregate_test_header(
        "v1.0", "extension:io.substrait:functions_arithmetic"
    )
    tests = """# basic
max((2.5, 0, 5.0, -2.5, -7.5)::fp32) = 5.0::fp32
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].func_name == "max"
    assert (
        test_file.testcases[0].base_uri == "extension:io.substrait:functions_arithmetic"
    )
    assert test_file.testcases[0].group.name == "basic"
    assert test_file.testcases[0].result == CaseLiteral("5.0", "fp32")
    assert test_file.testcases[0].args == [
        CaseLiteral(value=["2.5", "0", "5.0", "-2.5", "-7.5"], type="fp32")
    ]


def test_parse_window_func_test():
    header = make_window_test_header(
        "v1.0", "extension:io.substrait:functions_arithmetic"
    )
    tests = """# row_number tests
DEFINE f1(i32) = ((1998), (1999), (2000), (2001))
row_number() OVER f1 = (1, 2, 3, 4)::i64?
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].func_name == "row_number"
    assert test_file.testcases[0].args == []
    assert test_file.testcases[0].rows == [["1998"], ["1999"], ["2000"], ["2001"]]
    assert test_file.testcases[0].result == CaseLiteral(
        ["1", "2", "3", "4"], "i64?", nullable=True
    )


def test_parse_window_func_test_with_args():
    header = make_window_test_header(
        "v1.0", "extension:io.substrait:functions_arithmetic"
    )
    tests = """# lag tests
DEFINE f1(i32) = ((1998), (1999), (2000), (2001))
lag(col0, 2::i32, 5::i32) OVER f1 = (5, 5, 1998, 1999)::i32?
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].func_name == "lag"
    assert test_file.testcases[0].rows == [["1998"], ["1999"], ["2000"], ["2001"]]
    assert test_file.testcases[0].args == [
        AggregateArgument(
            column_name="col0", column_type="i32", table_name="", scalar_value=None
        ),
        AggregateArgument(
            column_name="",
            column_type="",
            table_name="",
            scalar_value=CaseLiteral("2", "i32"),
        ),
        AggregateArgument(
            column_name="",
            column_type="",
            table_name="",
            scalar_value=CaseLiteral("5", "i32"),
        ),
    ]
    assert test_file.testcases[0].result == CaseLiteral(
        ["5", "5", "1998", "1999"], "i32?", nullable=True
    )


def test_parse_window_func_test_empty_frame():
    header = make_window_test_header(
        "v1.0", "extension:io.substrait:functions_arithmetic"
    )
    tests = """# empty frame
DEFINE f1(i32) = ()
row_number() OVER f1 = ()::i64?
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].func_name == "row_number"
    assert test_file.testcases[0].rows == []
    assert test_file.testcases[0].result == CaseLiteral([], "i64?", nullable=True)


def test_parse_window_func_test_multiple_columns():
    header = make_window_test_header(
        "v1.0", "extension:io.substrait:functions_arithmetic"
    )
    tests = """# multi-column frame
DEFINE f1(fp64, fp64) = ((20, 20), (-3, -3), (1, 1), (10, 10))
corr(col0, col1) OVER f1 = (1, 1, 1, 1)::fp64?
"""
    test_file = parse_string(header + tests)
    assert len(test_file.testcases) == 1
    assert test_file.testcases[0].func_name == "corr"
    assert test_file.testcases[0].rows == [
        ["20", "20"],
        ["-3", "-3"],
        ["1", "1"],
        ["10", "10"],
    ]
    assert test_file.testcases[0].args == [
        AggregateArgument(
            column_name="col0", column_type="fp64", table_name="", scalar_value=None
        ),
        AggregateArgument(
            column_name="col1", column_type="fp64", table_name="", scalar_value=None
        ),
    ]
    assert test_file.testcases[0].result == CaseLiteral(
        ["1", "1", "1", "1"], "fp64?", nullable=True
    )


def test_parse_file_add():
    test_file = parse_one_file(get_test_path("cases/arithmetic/add.test"))
    assert len(test_file.testcases) == 15
    assert test_file.testcases[0].func_name == "add"
    assert (
        test_file.testcases[0].base_uri == "extension:io.substrait:functions_arithmetic"
    )
    assert test_file.include == "extension:io.substrait:functions_arithmetic"
    assert test_file.dependencies == []


def test_parse_file_max():
    test_file = parse_one_file(get_test_path("cases/arithmetic/max.test"))
    assert len(test_file.testcases) == 12
    assert test_file.testcases[0].func_name == "max"
    assert (
        test_file.testcases[0].base_uri == "extension:io.substrait:functions_arithmetic"
    )
    assert test_file.include == "extension:io.substrait:functions_arithmetic"
    assert test_file.dependencies == []


def test_parse_file_lt_datetime():
    test_file = parse_one_file(get_test_path("cases/datetime/lt_datetime.test"))
    assert len(test_file.testcases) == 13
    assert test_file.testcases[0].func_name == "lt"
    assert (
        test_file.testcases[0].base_uri == "extension:io.substrait:functions_datetime"
    )


def test_parse_file_power_decimal():
    test_file = parse_one_file(get_test_path("cases/arithmetic_decimal/power.test"))
    assert len(test_file.testcases) == 9
    assert test_file.testcases[0].func_name == "power"
    assert (
        test_file.testcases[0].base_uri
        == "extension:io.substrait:functions_arithmetic_decimal"
    )


@pytest.mark.parametrize(
    "input_func_test, position, expected_message",
    [
        (
            "add(-12::i8, +5::i8) = -7.0::i8",
            29,
            "no viable alternative at input '-7.0::i8'",
        ),
        (
            "add(123.5::i8, 5::i8) = 125::i8",
            11,
            "no viable alternative at input '123.5::i8'",
        ),
        (
            "add(123.5::i16, 5.5::i16) = 125::i16",
            11,
            "no viable alternative at input '123.5::i16'",
        ),
        (
            "add(123.5::i32, 5.5::i32) = 125::i32",
            21,
            "no viable alternative at input '5.5::i32'",
        ),
        (
            "add(123f::i64, 5.5::i64) = 125::i64",
            7,
            "no viable alternative at input '123f'",
        ),
        (
            "add(123::i64, 5_000::i64) = 5123::i64",
            15,
            "no viable alternative at input '5_000'",
        ),
        (
            "add(123::dec<38,10>, 5.0E::dec<38,10>) = 123::dec<38,10>",
            24,
            "no viable alternative at input '5.0E'",
        ),
        (
            "add(123::dec<38,10>, 1a.2::dec<38,10>) = 123::fp32",
            22,
            "no viable alternative at input '1a'",
        ),
        (
            "add(123::dec<38,10>, 1.2.3::dec<38,10>) = 123::fp32",
            24,
            "no viable alternative at input '1.2.'",
        ),
        (
            "add(123::dec<38,10>, +-12.3::dec<38,10>) = 123::i64",
            21,
            "extraneous input '+'",
        ),
        ("add(123::fp32, .5E2::fp32) = 123::fp32", 15, "extraneous input '.'"),
        ("add(123::fp32, 4.1::fp32) = ++123::fp32", 28, "extraneous input '+'"),
        (
            "add(123::fp32, 2.5E::fp32) = 123::fp32",
            18,
            "no viable alternative at input '2.5E'",
        ),
        (
            "add(123::fp32, 1.4E+::fp32) = 123::fp32",
            18,
            "no viable alternative at input '1.4E'",
        ),
        (
            "add(123::fp32, 3.E.5::fp32) = 123::fp32",
            17,
            "no viable alternative at input '3.E'",
        ),
    ],
)
def test_parse_errors_with_bad_scalar_testcases(
    input_func_test, position, expected_message
):
    header = (
        make_scalar_header("v1.0", "extension:io.substrait:functions_arithmetic")
        + "# basic\n"
    )
    with pytest.raises(ParseError) as pm:
        parse_string(header + input_func_test + "\n")
    assert f"Syntax error at line 5, column {position}: {expected_message}" in str(
        pm.value
    )


@pytest.mark.parametrize(
    "input_func_test, expected_message",
    [
        (
            "max((-12, +5)::i8) = -7.0::i8",
            "no viable alternative at input '-7.0::i8'",
        ),
        (
            "max((-12, 'arg')::str) = -7::i8",
            "All values in a column must have the same type",
        ),
        (
            """DEFINE t1(fp32, fp32) = ((20, 20), (-3, -3), (1, 1), (10,10), (5,5))
                corr(t1.col0, t2.col1) = 1::fp64""",
            "Table name in argument does not match the table name in the function call",
        ),
        (
            "((20, 20), (-3, -3), (1, 1), (10,10), (5,5)) corr(my_col::fp32, col0::fp32) = 1::fp64",
            "mismatched input 'fp32' expecting 'enum'",  # `my_col::fp32` gets recognized as enumArg which requires `::enum`
        ),
        (
            "((20, 20), (-3, -3), (1, 1), (10,10), (5,5)) corr(col0::fp32, column1::fp32) = 1::fp64",
            "mismatched input 'fp32' expecting 'enum'",  # `column1::fp32` gets recognized as enumArg which requires `::enum`
        ),
        (
            "((20, 20), (-3)) corr(col0::fp32, col1::fp32) = 1::fp64",
            "All rows in a table must have the same number of values",
        ),
        (
            """DEFINE t1(fp32) = ((20, 20), (-3, -3))
                corr(t1.col0) = 1::fp64""",
            "declares 1 column(s) but row has 2 value(s)",
        ),
    ],
)
def test_parse_errors_with_bad_aggregate_testcases(input_func_test, expected_message):
    header = (
        make_aggregate_test_header(
            "v1.0", "extension:io.substrait:functions_arithmetic"
        )
        + "# basic\n"
    )
    with pytest.raises(ParseError) as pm:
        parse_string(header + input_func_test + "\n")
    assert expected_message in str(pm.value)


@pytest.mark.parametrize(
    "input_func_test, expected_message",
    [
        (
            """DEFINE f1(i32) = ((1998), (1999), (2000), (2001))
                row_number() OVER f2 = (1, 2, 3, 4)::i64?""",
            "OVER references frame 'f2' but DEFINE declared 'f1'",
        ),
        (
            """DEFINE f1(i32) = ((1998), (1999), (2000), (2001))
                row_number() OVER f1 = (1, 2, 3)::i64?""",
            "Window result has 3 value(s) but frame 'f1' has 4 row(s)",
        ),
    ],
)
def test_parse_errors_with_bad_window_testcases(input_func_test, expected_message):
    header = (
        make_window_test_header("v1.0", "extension:io.substrait:functions_arithmetic")
        + "# basic\n"
    )
    with pytest.raises(ParseError) as pm:
        parse_string(header + input_func_test + "\n")
    assert expected_message in str(pm.value)


@pytest.mark.parametrize(
    "input_func_test",
    [
        "f1(1::i8, 2::i16, 3::i32, 4::i64) = -7.0::fp32",
        "f2(1.0::fp32, 2.0::fp64) = -7.0::fp32",
        "f3('a'::str, 'b'::string) = 'c'::str",
        "f4(false::bool, true::boolean) = false::bool",
        "f5(1.1::dec, 2.2::decimal) = 3.3::dec",
        "f6(1.1::dec<38,10>, 2.2::dec<38,10>) = 3.3::dec<38,10>",
        "f7(1.1::dec<38,10>, 2.2::decimal<38,10>) = 3.3::decimal<38,10>",
        "f8(1991-01-01::date) = 2001-01-01::date",
        "f9(13:01:01.2345678::pt<6>) = 23:59:59.999::pt<6>",
        "f10(1991-01-01T01:02:03.456::pts<6>, 1991-01-01T00:00:00::pts<6>) = 1991-01-01T22:33:44::pts<6>",
        "f11(1991-01-01T01:02:03.456+05:30::ptstz<6>, 1991-01-01T00:00:00+15:30::ptstz<6>) = 23::i32",
        "f12(1991-01-01::date, 5::i64) = 1991-01-01T00:00:00+15:30::ptstz<6>",
        "f13(P10Y5M::interval_year, 5::i64) = P15Y5M::interval_year",
        "f14(P10Y5M::iyear, 5::i64) = P15Y5M::iyear",
        "f15(P10DT5H6M7.2000S::interval_day<6>, 5::i64) = P10DT10H6M7.2000S::interval_day<6>",
        "f16(P10DT6M7.200S::interval_day<3>, 5::i64) = P10DT11M7.200S::interval_day<3>",
        "f16(P10DT6M0.2000S::iday<4>, 5::i64) = P10DT11M5.2000S::iday<4>",
        "f16(P10DT6M7S::interval_day, 5::i64) = P10DT11M7S::interval_day",
        "f17(P10Y5M10DT6M7S::interval_compound, 5::i64) = P10Y5M10DT6M7S::interval_compound",
        "f17(P10Y5M10DT6M7.200S::interval_compound<3>, 5::i64) = P10Y5M10DT6M7.200S::interval_compound<3>",
        "f17(P10Y5M10DT6M0.2000S::icompound<4>, 5::i64) = P10Y5M10DT6M0.2000S::icompound<4>",
        "ltrim('abcabcdef'::str, 'abc'::str) [spaces_only:FALSE] = 'def'::str",
        "concat('abcd'::str, Null::str?) [null_handling:ACCEPT_NULLS] = Null::str?",
        "concat('abcd'::str, Null::str?) [null_handling:IGNORE_NULLS] = 'abcd'::str",
        "concat(Null::str?) [null_handling:ACCEPT_NULLS] = Null::str?",
        "regexp_string_split('Hello'::str, 'Hel+?'::str) = ['', 'lo']::List<str>",
        "regexp_replace('USD100'::str, '(?<=USD)\\d{3}'::str, '999'::str) [lookaround:TRUE] = 'USD999'::str",
        "divide(5::i64, 0::i64) [on_division_by_zero:LIMIT] = inf::fp64",
        "modulus(5::i8, 0::i8) [on_domain_error:Null] = Null::i8?",
        "modulus(8::i8, -3::i8) [division_type:TRUNCATE] = 2::i8",
        "and(true::bool, false::bool) = false::bool",
        "or(true::bool, false::boolean) = true::bool",
        "not(true::bool) = false::bool",
        "is_null(Null::str?) = true::bool",
        "logb(2.0::fp64, 0.0::fp64) [on_log_zero:MINUS_INFINITY] = -inf::fp64",
        "logb(10::fp64, -inf::fp64) [on_domain_error:NONE] = Null::fp64?",
        "regexp_string_split('HHHelloooo'::str, 'Hel+'::str) = ['HH', 'oooo']::List<str>",
        "octet_length(''::str) = 0::i64",
        "octet_length(' '::str) = 1::i64",
        "octet_length('aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'::str) = 48::i64",
        "concat('abcd'::varchar<9>, Null::str?) [null_handling:ACCEPT_NULLS] = Null::str?",
        "concat('abcd'::vchar<9>, 'ef'::varchar<9>) = Null::vchar?<9>",
        "concat('abcd'::vchar<9>, 'ef'::fixedchar<9>) = Null::fchar?<9>",
        "concat('abcd'::fbin<9>, 'ef'::fixedbinary<9>) = Null::fbin?<9>",
        "f35(1991-01-01T01:02:03.456::pts<3>) = 1991-01-01T01:02:30.123123::precision_timestamp<3>",
        "f36(1991-01-01T01:02:03.456::pts<3>, 1991-01-01T01:02:30.123123::precision_timestamp<3>) = 123456::i64",
        "f37(1991-01-01T01:02:03.123456::pts<6>, 1991-01-01T04:05:06.456::precision_timestamp<6>) = 123456::i64",
        "f38(1991-01-01T01:02:03.456+05:30::ptstz<3>) = 1991-01-01T00:00:00+15:30::precision_timestamp_tz<3>",
        "f39(1991-01-01T01:02:03.123456+05:30::ptstz<6>) = 1991-01-01T00:00:00+15:30::precision_timestamp_tz<6>",
        "logb(10::fp64, -inf::fp64) [on_domain_error:ERROR] = <!ERROR>",
        "bitwise_and(-31766::dec<5, 0>, 900::dec<3, 0>) = 896::dec<5, 0>",
        "or(true::bool, true::bool) = true::bool",
        "between(5::i8, 0::i8, 127::i8) = true::bool",
    ],
)
def test_parse_various_scalar_func_argument_types(input_func_test):
    header = (
        make_scalar_header("v1.0", "extension:io.substrait:functions_arithmetic")
        + "# basic\n"
    )
    test_file = parse_string(header + input_func_test + "\n")
    assert len(test_file.testcases) == 1


@pytest.mark.parametrize(
    "input_func_test",
    [
        "f1((1, 2, 3, 4)::i64) = -7.0::fp32",
        "((20, 20), (-3, -3), (1, 1), (10,10), (5,5)) count_star() = 1::fp64",
        "((20), (3), (1), (10), (5)) count_star() = 1::fp64",
        """DEFINE t1(fp32, fp32) = ((20, 20), (-3, -3), (1, 1), (10,10), (5,5))
            count_star() = 1::fp64""",
        "((20, 20), (-3, -3), (1, 1), (10,10), (5,5)) corr(col0::fp32, col1::fp32) = 1::fp64",
        """DEFINE t1(fp32, fp32) = ((20, -20), (-3, 3), (1, -1), (10, -10), (5, -5))
corr(t1.col0, t1.col1) = -1::fp64""",
    ],
)
def test_parse_various_aggregate_scalar_func_argument_types(input_func_test):
    header = (
        make_aggregate_test_header(
            "v1.0", "extension:io.substrait:functions_arithmetic"
        )
        + "# basic\n"
    )
    test_file = parse_string(header + input_func_test + "\n")
    assert len(test_file.testcases) == 1


@pytest.mark.parametrize(
    "input_func_test, expected_literals",
    [
        # Integer types
        ("add(1::i8?, 2::i8?) = 3::i8?", [("1", "i8?"), ("2", "i8?"), ("3", "i8?")]),
        (
            "add(1::i16?, 2::i32?) = 3::i64?",
            [("1", "i16?"), ("2", "i32?"), ("3", "i64?")],
        ),
        # Float types
        (
            "add(1.0::fp32?, 2.0::fp64?) = 3.0::fp64?",
            [("1.0", "fp32?"), ("2.0", "fp64?"), ("3.0", "fp64?")],
        ),
        # Decimal
        (
            "add(1.5::dec?, 2.5::dec?) = 4.0::dec?",
            [("1.5", "dec?"), ("2.5", "dec?"), ("4.0", "dec?")],
        ),
        # List
        (
            "concat([1, 2]::List?<i8>, [3]::List?<i8>) = [1, 2, 3]::List?<i8>",
            [
                (["1", "2"], "List?<i8>"),
                (["3"], "List?<i8>"),
                (["1", "2", "3"], "List?<i8>"),
            ],
        ),
        # Date and time types
        (
            "lt(2020-01-01::date?, 2020-01-02::date?) = true::bool",
            [("2020-01-01", "date?"), ("2020-01-02", "date?"), ("true", "bool")],
        ),
        (
            "lt(12:00:00::pt?<6>, 13:00:00::pt?<6>) = true::bool",
            [("12:00:00", "pt?<6>"), ("13:00:00", "pt?<6>"), ("true", "bool")],
        ),
        (
            "lt(2020-01-01T12:00:00::pts?<6>, 2020-01-02T12:00:00::pts?<6>) = true::bool",
            [
                ("2020-01-01T12:00:00", "pts?<6>"),
                ("2020-01-02T12:00:00", "pts?<6>"),
                ("true", "bool"),
            ],
        ),
        (
            "lt(2020-01-01T12:00:00+00:00::ptstz?<6>, 2020-01-02T12:00:00+00:00::ptstz?<6>) = true::bool",
            [
                ("2020-01-01T12:00:00+00:00", "ptstz?<6>"),
                ("2020-01-02T12:00:00+00:00", "ptstz?<6>"),
                ("true", "bool"),
            ],
        ),
        # Interval types
        (
            "lt(P1Y::iyear?, P2Y::iyear?) = true::bool",
            [("P1Y", "iyear?"), ("P2Y", "iyear?"), ("true", "bool")],
        ),
        (
            "lt(P1D::iday?, P2D::iday?) = true::bool",
            [("P1D", "iday?"), ("P2D", "iday?"), ("true", "bool")],
        ),
        # Precision time types
        (
            "lt(12:00:00.123::pt?<3>, 13:00:00.456::pt?<3>) = true::bool",
            [("12:00:00.123", "pt?<3>"), ("13:00:00.456", "pt?<3>"), ("true", "bool")],
        ),
        (
            "lt(2020-01-01T12:00:00.123::pts?<3>, 2020-01-02T12:00:00.456::pts?<3>) = true::bool",
            [
                ("2020-01-01T12:00:00.123", "pts?<3>"),
                ("2020-01-02T12:00:00.456", "pts?<3>"),
                ("true", "bool"),
            ],
        ),
        (
            "lt(2020-01-01T12:00:00.123+00:00::ptstz?<3>, 2020-01-02T12:00:00.456+00:00::ptstz?<3>) = true::bool",
            [
                ("2020-01-01T12:00:00.123+00:00", "ptstz?<3>"),
                ("2020-01-02T12:00:00.456+00:00", "ptstz?<3>"),
                ("true", "bool"),
            ],
        ),
    ],
)
def test_nullable_types(input_func_test, expected_literals):
    header = (
        make_scalar_header("v1.0", "extension:io.substrait:functions_arithmetic")
        + "# basic\n"
    )
    test_file = parse_string(header + input_func_test + "\n")
    assert len(test_file.testcases) == 1
    testcase = test_file.testcases[0]
    assert [*testcase.args, testcase.result] == [
        CaseLiteral(value, type_str, nullable="?" in type_str)
        for value, type_str in expected_literals
    ]


@pytest.mark.parametrize(
    "input_func_test, column",
    [
        ("add([1, 2]::List?<i8>?, [3]::List?<i8>) = [1]::List?<i8>", 21),
        ("add(1.5::dec??, 2.5::dec?) = 4.0::dec?", 13),
        ("add('abc'::fchar?<3>?, 'def'::fchar?<3>) = 'abcdef'::fchar?<6>", 20),
        ("add('abc'::vchar?<10>?, 'def'::vchar?<10>) = 'abcdef'::vchar?<10>", 21),
        ("add('abc'::fbin?<3>?, 'def'::fbin?<3>) = 'abcdef'::fbin?<6>", 19),
        ("add(P1D::iday??, P2D::iday?) = P3D::iday?", 14),
        ("add(12:00:00::pt?<3>?, 13:00:00::pt?<3>) = 01:00:00::pt?<3>", 20),
        (
            "add(2020-01-01T12:00:00::pts?<3>?, 2020-01-02T12:00:00::pts?<3>) = 1::i64",
            32,
        ),
        (
            "add(2020-01-01T12:00:00+00:00::ptstz?<3>?, 2020-01-02T12:00:00+00:00::ptstz?<3>) = 1::i64",
            40,
        ),
    ],
)
def test_double_nullable_rejected(input_func_test, column):
    """Verify that double-nullable syntax (e.g., Type??) is rejected by the parser."""
    header = (
        make_scalar_header("v1.0", "extension:io.substrait:functions_arithmetic")
        + "# basic\n"
    )
    with pytest.raises(ParseError) as pm:
        parse_string(header + input_func_test + "\n")
    assert (
        f"Syntax error at line 5, column {column}: mismatched input '?' expecting ')'"
        in str(pm.value)
    )
