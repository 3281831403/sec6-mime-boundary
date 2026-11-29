"""Multipart MIME boundary validation and part extraction.

A message is split only on delimiter lines that match the declared boundary
exactly.  Preamble and epilogue text is discarded, nested multiparts are walked
depth first, and parameters are unquoted before their values are used.
"""

from __future__ import annotations

CRLF = "\r\n"
_BOUNDARY_CHARS = set(
    "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "'()+_,-./:=? "
)
MAX_BOUNDARY_LENGTH = 70


def validate_boundary(boundary):
    """Return ``boundary`` when RFC 2046 accepts it."""
    if not isinstance(boundary, str):
        raise ValueError("boundary must be a string")
    if not 1 <= len(boundary) <= MAX_BOUNDARY_LENGTH:
        raise ValueError("boundary length out of range")
    if boundary.endswith(" "):
        raise ValueError("boundary must not end with a space")
    for char in boundary:
        if char not in _BOUNDARY_CHARS:
            raise ValueError("illegal character in boundary")
    return boundary


def parse_parts(body, boundary):
    """Split ``body`` into ordered parts with lower-cased header names.

    Only lines exactly equal to ``"--" + boundary`` (and its closing
    ``"--"`` counterpart) act as separators: transport padding is not
    accepted, so a look-alike line stays part of the surrounding body.
    The preamble before the first delimiter and the epilogue after the
    close delimiter are discarded.  The close delimiter is mandatory.
    """
    validate_boundary(boundary)
    if not isinstance(body, str):
        raise ValueError("body must be a string")
    if "\n" in body.replace(CRLF, ""):
        raise ValueError("bare line feed in body")
    delimiter = "--" + boundary
    close = delimiter + "--"
    lines = body.split(CRLF)
    parts = []
    state = "preamble"
    headers = {}
    payload = []
    started = False
    closed = False
    for line in lines:
        if line == close:
            if not started:
                raise ValueError("missing boundary delimiter")
            if state == "headers":
                raise ValueError("part without a body separator")
            if state == "body":
                parts.append({"headers": headers, "body": CRLF.join(payload)})
            closed = True
            headers = {}
            payload = []
            state = "done"
            continue
        if line == delimiter:
            if state == "headers":
                raise ValueError("part without a body separator")
            if state == "body":
                parts.append({"headers": headers, "body": CRLF.join(payload)})
            started = True
            headers = {}
            payload = []
            state = "headers"
            continue
        if state in ("preamble", "done"):
            continue
        if state == "headers":
            if line == "":
                state = "body"
                continue
            if ":" not in line:
                raise ValueError("malformed header line")
            name, _, value = line.partition(":")
            name = name.strip().lower()
            if not name:
                raise ValueError("empty header name")
            if name in headers:
                raise ValueError("duplicate header")
            headers[name] = value.strip()
            continue
        payload.append(line)
    if not started:
        raise ValueError("missing boundary delimiter")
    if not closed:
        raise ValueError("missing close delimiter")
    return parts


def content_type_params(value):
    """Return the parameters of a content type value with quotes removed."""
    if not isinstance(value, str):
        raise ValueError("content type must be a string")
    pieces = []
    current = []
    quoted = False
    escaped = False
    for char in value:
        if escaped:
            current.append(char)
            escaped = False
            continue
        if quoted and char == "\\":
            current.append(char)
            escaped = True
            continue
        if char == '"':
            quoted = not quoted
            current.append(char)
            continue
        if char == ";" and not quoted:
            pieces.append("".join(current))
            current = []
            continue
        current.append(char)
    if escaped:
        raise ValueError("dangling escape")
    if quoted:
        raise ValueError("unterminated quoted string")
    pieces.append("".join(current))
    media_type = pieces[0].strip().lower()
    if "/" not in media_type:
        raise ValueError("malformed media type")
    params = {}
    for piece in pieces[1:]:
        piece = piece.strip()
        if not piece:
            continue
        name, sep, raw = piece.partition("=")
        if not sep:
            raise ValueError("malformed parameter")
        name = name.strip().lower()
        if not name:
            raise ValueError("empty parameter name")
        if name in params:
            raise ValueError("duplicate parameter")
        raw = raw.strip()
        if raw.startswith('"'):
            if len(raw) < 2 or not raw.endswith('"'):
                raise ValueError("malformed quoted string")
            quoted_text = raw[1:-1]
            out = []
            index = 0
            while index < len(quoted_text):
                char = quoted_text[index]
                if char == "\\":
                    if index + 1 >= len(quoted_text):
                        raise ValueError("dangling escape")
                    out.append(quoted_text[index + 1])
                    index += 2
                    continue
                out.append(char)
                index += 1
            params[name] = "".join(out)
        else:
            if any(char in ' \t"' for char in raw):
                raise ValueError("malformed token")
            params[name] = raw
    return params


def boundary_of(content_type):
    """Return the boundary parameter of ``content_type`` when there is one."""
    if not isinstance(content_type, str) or not content_type:
        return None
    params = content_type_params(content_type)
    boundary = params.get("boundary")
    if boundary is None:
        return None
    return validate_boundary(boundary)


def has_close_delimiter(body, boundary):
    """Return True when a complete close delimiter line is present."""
    validate_boundary(boundary)
    if not isinstance(body, str):
        raise ValueError("body must be a string")
    close = "--" + boundary + "--"
    return any(line == close for line in body.split(CRLF))


def walk_parts(body, boundary, max_depth=5):
    """Return all parts, nested ones included, in depth-first order.

    Each entry carries a 1-based ``level``: top-level parts are level 1,
    parts found inside a nested multipart at level ``n`` are level
    ``n + 1``.  Nesting deeper than ``max_depth`` raises ``ValueError``.
    """
    if not isinstance(max_depth, int) or isinstance(max_depth, bool) or max_depth < 1:
        raise ValueError("max_depth must be a positive integer")
    found = []

    def visit(blob, current, level):
        for part in parse_parts(blob, current):
            found.append(
                {"level": level, "headers": part["headers"], "body": part["body"]}
            )
            nested = boundary_of(part["headers"].get("content-type", ""))
            if nested is not None:
                if level >= max_depth:
                    raise ValueError("multipart nesting too deep")
                visit(part["body"], nested, level + 1)

    visit(body, boundary, 1)
    return found
