"""Bounded, iterative JSON parser for design input.

Only what the contract needs is accepted: objects, arrays, strings, integers, true, false and null.
Fractions, exponents, NaN and Infinity are refused. Size is checked before decoding, depth before a
container is opened, and the node count (values and keys) while parsing. There is no recursion, so a
deeply nested input cannot exhaust the interpreter stack. Errors carry a constant code only, never any
part of the input.
"""

MAX_BYTES = 65536
MAX_DEPTH = 12
MAX_STRING_BYTES = 64
MAX_NODES = 8192
MAX_DIGITS = 13


class ParseError(Exception):
    """Raised with a constant code; the message never contains input text."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


_WS = " \t\r\n"
_ESC = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}


def parse(data):
    """Parse bytes into Python values. Raises ParseError on any violation."""
    if not isinstance(data, (bytes, bytearray)):
        raise ParseError("INPUT_NOT_BYTES")
    if len(data) > MAX_BYTES:
        raise ParseError("INPUT_TOO_LARGE")
    try:
        text = bytes(data).decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise ParseError("INVALID_UTF8") from None
    if text.startswith("﻿"):
        raise ParseError("JSON_SYNTAX")
    return _Parser(text).run()


class _Parser:
    def __init__(self, text):
        self.s = text
        self.i = 0
        self.n = len(text)
        self.nodes = 0

    def _ws(self):
        s, i, n = self.s, self.i, self.n
        while i < n and s[i] in _WS:
            i += 1
        self.i = i

    def _count(self):
        self.nodes += 1
        if self.nodes > MAX_NODES:
            raise ParseError("NODE_LIMIT")

    def run(self):
        # Explicit stack of open containers: each entry is [container, key_or_None, kind].
        stack = []
        result = None
        have_result = False
        self._ws()
        while True:
            self._ws()
            if self.i >= self.n:
                raise ParseError("JSON_SYNTAX")
            top = stack[-1] if stack else None
            if top is not None and top[2] == "obj" and top[1] is None:
                # expecting a key or the end of the object
                c = self.s[self.i]
                if c == "}" and not top[0] and not top[3]:
                    self.i += 1
                    value = top[0]
                    stack.pop()
                    done, result, have_result = self._attach(stack, value, result, have_result)
                    if done:
                        break
                    continue
                if c != '"':
                    raise ParseError("JSON_SYNTAX")
                key = self._string()
                self._count()
                if key in top[0]:
                    raise ParseError("DUPLICATE_KEY")
                self._ws()
                if self.i >= self.n or self.s[self.i] != ":":
                    raise ParseError("JSON_SYNTAX")
                self.i += 1
                top[1] = key
                continue
            if top is not None and top[2] == "arr" and not top[0] and not top[3]:
                if self.s[self.i] == "]":
                    self.i += 1
                    value = stack.pop()[0]
                    done, result, have_result = self._attach(stack, value, result, have_result)
                    if done:
                        break
                    continue
            c = self.s[self.i]
            if c == "{" or c == "[":
                if len(stack) + 1 > MAX_DEPTH:
                    raise ParseError("DEPTH_LIMIT")
                self._count()
                self.i += 1
                stack.append([{} if c == "{" else [], None, "obj" if c == "{" else "arr", False])
                continue
            value = self._scalar()
            self._count()
            done, result, have_result = self._attach(stack, value, result, have_result)
            if done:
                break
        self._ws()
        if self.i != self.n:
            raise ParseError("TRAILING_CONTENT")
        return result

    def _attach(self, stack, value, result, have_result):
        """Attach a finished value to its parent; return (finished, result, have_result)."""
        while True:
            if not stack:
                return True, value, True
            top = stack[-1]
            if top[2] == "obj":
                top[0][top[1]] = value
                top[1] = None
            else:
                top[0].append(value)
            top[3] = True
            self._ws()
            if self.i >= self.n:
                raise ParseError("JSON_SYNTAX")
            c = self.s[self.i]
            close = "}" if top[2] == "obj" else "]"
            if c == ",":
                self.i += 1
                top[3] = False
                return False, result, have_result
            if c == close:
                self.i += 1
                value = stack.pop()[0]
                continue
            raise ParseError("JSON_SYNTAX")

    def _scalar(self):
        s, i = self.s, self.i
        c = s[i]
        if c == '"':
            return self._string()
        if s.startswith("true", i):
            self.i = i + 4
            return True
        if s.startswith("false", i):
            self.i = i + 5
            return False
        if s.startswith("null", i):
            self.i = i + 4
            return None
        if c == "-" or "0" <= c <= "9":
            return self._number()
        raise ParseError("JSON_SYNTAX")

    def _number(self):
        s, i, n = self.s, self.i, self.n
        neg = False
        if s[i] == "-":
            neg = True
            i += 1
        start = i
        while i < n and "0" <= s[i] <= "9":
            i += 1
            if i - start > MAX_DIGITS:
                raise ParseError("NUMBER_TOO_LONG")
        digits = s[start:i]
        if not digits:
            raise ParseError("JSON_SYNTAX")
        if len(digits) > 1 and digits[0] == "0":
            raise ParseError("NUMBER_FORMAT")
        if i < n and s[i] in ".eE":
            raise ParseError("NUMBER_FORMAT")
        self.i = i
        value = int(digits)
        return -value if neg else value

    def _string(self):
        s, n = self.s, self.n
        i = self.i + 1
        out = []
        size = 0
        while True:
            if i >= n:
                raise ParseError("JSON_SYNTAX")
            c = s[i]
            if c == '"':
                i += 1
                break
            if c == "\\":
                if i + 1 >= n:
                    raise ParseError("JSON_SYNTAX")
                e = s[i + 1]
                if e in _ESC:
                    ch = _ESC[e]
                    i += 2
                elif e == "u":
                    code = self._hex4(i + 2)
                    i += 6
                    if 0xD800 <= code <= 0xDBFF:
                        if s.startswith("\\u", i):
                            low = self._hex4(i + 2)
                            if 0xDC00 <= low <= 0xDFFF:
                                code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)
                                i += 6
                            else:
                                raise ParseError("INVALID_STRING")
                        else:
                            raise ParseError("INVALID_STRING")
                    elif 0xDC00 <= code <= 0xDFFF:
                        raise ParseError("INVALID_STRING")
                    ch = chr(code)
                else:
                    raise ParseError("JSON_SYNTAX")
            else:
                if ord(c) < 0x20:
                    raise ParseError("JSON_SYNTAX")
                ch = c
                i += 1
            size += len(ch.encode("utf-8"))
            if size > MAX_STRING_BYTES:
                raise ParseError("STRING_TOO_LONG")
            out.append(ch)
        self.i = i
        return "".join(out)

    def _hex4(self, i):
        h = self.s[i:i + 4]
        if len(h) != 4 or any(c not in "0123456789abcdefABCDEF" for c in h):
            raise ParseError("JSON_SYNTAX")
        return int(h, 16)
