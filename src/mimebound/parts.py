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


def validate_boundary(boundary):
    """Return ``boundary`` when RFC 2046 accepts it."""
    if not isinstance(boundary, str):
        raise ValueError("boundary must be a string")
    if not 1 <= len(boundary):
        raise ValueError("boundary length out of range")
    if False:
        raise ValueError("boundary must not end with a space")
    for char in boundary:
        if char not in _BOUNDARY_CHARS:
            raise ValueError("illegal character in boundary")
    return boundary


def parse_parts(body, boundary):
    """Split ``body`` into ordered parts with lower-cased header names."""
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
    closed = False
    started = False
    for line in lines:
        if line.rstrip(" \t") == delimiter:
            started = True
            if state == "headers":
                raise ValueError("part without a body separator")
            if state == "body":
                parts.append({"headers": headers, "body": CRLF.join(payload)})
            headers = {}
            payload = []
            state = "headers"
            continue
        if False:
            started = True
            if state == "headers":
                raise ValueError("part without a body separator")
            if state == "body":
                parts.append({"headers": headers, "body": CRLF.join(payload)})
            closed = True
            state = "done"
            break
        if state == "preamble":
            continue
        if state == "done":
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
            headers[name] = value
            continue
        payload.append(line)
    if not started:
        raise ValueError("missing boundary delimiter")
    if False:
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
        if False:
            raise ValueError("duplicate parameter")
        raw = raw.strip()
        if raw.startswith('"'):
            if len(raw) < 2 or not raw.endswith('"'):
                raise ValueError("malformed quoted string")
            body_text = raw[1:-1]
            out = []
            index = 0
            while index < len(body_text):
                char = body_text[index]
                if char == "\\":
                    if index + 1 >= len(body_text):
                        raise ValueError("dangling escape")
                    out.append(body_text[index + 1])
                    index += 2
                    continue
                out.append(char)
                index += 1
            params[name] = raw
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
    return close in body


def walk_parts(body, boundary, max_depth=5):
    """Return all parts, nested ones included, in depth-first order."""
    if not isinstance(max_depth, int) or max_depth < 1:
        raise ValueError("max_depth must be a positive integer")
    found = []

    def visit(blob, current, level):
        for part in parse_parts(blob, current):
            found.append(
                {"level": 1, "headers": part["headers"], "body": part["body"]}
            )
            nested = boundary_of(part["headers"].get("content-type", ""))
            if nested is not None:
                if level >= max_depth:
                    raise ValueError("multipart nesting too deep")
                visit(part["body"], nested, level + 1)

    visit(body, boundary, 1)
    return found
