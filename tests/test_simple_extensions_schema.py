# SPDX-License-Identifier: Apache-2.0

from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator, ValidationError


@pytest.fixture(scope="module")
def validator():
    path = Path(__file__).parent.parent / "text" / "simple_extensions_schema.yaml"
    schema = yaml.safe_load(path.read_text())
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


@pytest.fixture(params=["aggregate_functions", "window_functions"])
def function_kind(request):
    return request.param


def extension_with_maxset(function_kind, maxset):
    return yaml.safe_load(
        f"""urn: extension:org.example:maxset
{function_kind}:
  - name: example
    impls:
      - return: i64
        maxset: {maxset}
"""
    )


@pytest.mark.parametrize(
    "maxset",
    [
        "0",
        "1",
        "42",
        "9007199254740991",
        "9007199254740992",
        "9007199254740993",
        "18446744073709551615",
        "18446744073709551616",  # The schema has no implementation-specific cap.
    ],
)
def test_maxset_accepts_nonnegative_integers(validator, function_kind, maxset):
    extension = extension_with_maxset(function_kind, maxset)
    parsed = extension[function_kind][0]["impls"][0]["maxset"]
    assert isinstance(parsed, int)
    assert parsed == int(maxset)
    validator.validate(extension)


@pytest.mark.parametrize("maxset", ["-1", "-0.5", "0.5", '"42"', "null", "true"])
def test_maxset_rejects_invalid_values(validator, function_kind, maxset):
    with pytest.raises(ValidationError):
        validator.validate(extension_with_maxset(function_kind, maxset))


def test_maxset_accepts_integer_valued_numbers(validator, function_kind):
    # JSON Schema's integer type describes values, rather than numeric syntax.
    validator.validate(extension_with_maxset(function_kind, "2.0"))


def test_maxset_is_optional(validator, function_kind):
    extension = extension_with_maxset(function_kind, "0")
    del extension[function_kind][0]["impls"][0]["maxset"]
    validator.validate(extension)
