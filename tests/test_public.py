"""Public contract tests for multipart MIME splitting."""

from __future__ import annotations

import pytest

from mimebound import content_type_params, parse_parts, validate_boundary


def test_boundary_length_is_bounded() -> None:
    assert validate_boundary("a" * 70) == "a" * 70
    with pytest.raises(ValueError):
        validate_boundary("a" * 71)


def test_boundary_must_not_end_with_space() -> None:
    assert validate_boundary("a b") == "a b"
    with pytest.raises(ValueError):
        validate_boundary("abc ")


def test_two_parts_are_split_and_bodies_trimmed() -> None:
    body = "--b1\r\nContent-Type: text/plain\r\n\r\nhello\r\n--b1\r\n\r\nworld\r\n--b1--"
    parts = parse_parts(body, "b1")
    assert [part["body"] for part in parts] == ["hello", "world"]
    assert parts[0]["headers"]["content-type"] == "text/plain"


def test_a_delimiter_with_trailing_space_is_not_a_separator() -> None:
    body = "--b1\r\n\r\nx\r\n--b1 \r\n--b1--"
    parts = parse_parts(body, "b1")
    assert len(parts) == 1
    assert parts[0]["body"] == "x\r\n--b1 "


def test_quoted_parameters_are_unquoted() -> None:
    params = content_type_params('multipart/mixed; boundary="a b"; charset=utf-8')
    assert params == {"boundary": "a b", "charset": "utf-8"}