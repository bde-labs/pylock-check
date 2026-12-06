import datetime
from typing import Any, Dict, List, Set

NL = chr(10)
BS = chr(92)
SPACE = (" ", chr(9), chr(13))
BARE = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
ESCAPES = {"b": chr(8), "t": chr(9), "n": chr(10), "f": chr(12), "r": chr(13), '"': '"', BS: BS}


class TomlError(Exception):
    pass


def num(text: str, size: int) -> int:
    if len(text) != size or not (text.isascii() and text.isdigit()):
        raise ValueError("digits")
    return int(text)


def clock(text: str) -> datetime.time:
    if len(text) < 8 or text[2] != ":" or text[5] != ":":
        raise ValueError("time")
    micro = 0
    if len(text) > 8:
        frac = text[9:]
        if text[8] != "." or not (frac.isascii() and frac.isdigit()):
            raise ValueError("fraction")
        micro = int((frac + "000000")[:6])
    return datetime.time(num(text[:2], 2), num(text[3:5], 2), num(text[6:8], 2), micro)


def when(text: str) -> Any:
    if text[2:3] == ":":
        return clock(text)
    day = datetime.date(num(text[:4], 4), num(text[5:7], 2), num(text[8:10], 2))
    if text[4:5] != "-" or text[7:8] != "-":
        raise ValueError("date")
    if len(text) == 10:
        return day
    if text[10] not in ("T", "t", " "):
        raise ValueError("separator")
    rest = text[11:]
    zone = None
    if rest[-1:] in ("Z", "z"):
        zone, rest = datetime.timezone.utc, rest[:-1]
    elif len(rest) > 6 and rest[-6] in ("+", "-") and rest[-3] == ":":
        sign = 1 if rest[-6] == "+" else -1
        zone = datetime.timezone(sign * datetime.timedelta(hours=num(rest[-5:-3], 2), minutes=num(rest[-2:], 2)))
        rest = rest[:-6]
    return datetime.datetime.combine(day, clock(rest), tzinfo=zone)


def number(token: str) -> Any:
    plain = token.replace("_", "")
    if plain[-1] == "." or not plain.isascii():
        raise ValueError("number")
    bare = plain.lstrip("+-")
    if bare[:1] not in tuple("0123456789"):
        raise ValueError("number")
    if not bare.isdigit():
        return float(plain)
    if len(bare) > 1 and bare[0] == "0":
        raise ValueError("leading zero")
    return int(plain)


def put(table: Dict[str, Any], path: List[str], value: Any) -> None:
    for part in path[:-1]:
        table = table.setdefault(part, {})
        if not isinstance(table, dict):
            raise TomlError("key conflict")
    if path[-1] in table:
        raise TomlError("duplicate key")
    table[path[-1]] = value


def open_table(root: Dict[str, Any], path: List[str], array: bool, made: Set[int]) -> Dict[str, Any]:
    node: Any = root
    for n, part in enumerate(path):
        if array and n == len(path) - 1:
            items = node.setdefault(part, [])
            if not isinstance(items, list):
                raise TomlError("key conflict")
            items.append({})
            return items[-1]
        node = node.setdefault(part, {})
        if isinstance(node, list) and node:
            node = node[-1]
        if not isinstance(node, dict):
            raise TomlError("key conflict")
    if not array:
        if id(node) in made:
            raise TomlError("table defined twice")
        made.add(id(node))
    return node


class Reader:
    def __init__(self, text: str) -> None:
        self.text = text
        self.i = 0

    def peek(self) -> str:
        return self.text[self.i:self.i + 1]

    def blanks(self, lines: bool) -> None:
        while self.i < len(self.text):
            c = self.text[self.i]
            if c in SPACE or (lines and c == NL):
                self.i += 1
            elif c == "#":
                while self.i < len(self.text) and self.text[self.i] != NL:
                    self.i += 1
            else:
                return

    def equals(self) -> None:
        self.blanks(False)
        if self.peek() != "=":
            raise TomlError("expected =")
        self.i += 1

    def key(self) -> List[str]:
        parts: List[str] = []
        while True:
            self.blanks(False)
            if self.peek() in ('"', "'"):
                parts.append(self.string())
            else:
                j = self.i
                while j < len(self.text) and self.text[j] in BARE:
                    j += 1
                if j == self.i:
                    raise TomlError("invalid key")
                parts.append(self.text[self.i:j])
                self.i = j
            self.blanks(False)
            if self.peek() != ".":
                return parts
            self.i += 1

    def string(self) -> str:
        quote = self.text[self.i]
        if self.text.startswith(quote * 3, self.i):
            raise TomlError("multi-line strings are not supported")
        self.i += 1
        out: List[str] = []
        while True:
            c = self.peek()
            if c == "" or c == NL:
                raise TomlError("unterminated string")
            self.i += 1
            if c == quote:
                return "".join(out)
            if c != BS or quote == "'":
                out.append(c)
                continue
            esc = self.peek()
            self.i += 1
            if esc != "" and esc in ESCAPES:
                out.append(ESCAPES[esc])
            elif esc == "u" and self.text[self.i:self.i + 4].isalnum():
                try:
                    out.append(chr(int(self.text[self.i:self.i + 4], 16)))
                except ValueError:
                    raise TomlError("invalid escape")
                self.i += 4
            else:
                raise TomlError("invalid escape")

    def value(self) -> Any:
        self.blanks(False)
        c = self.peek()
        if c in ('"', "'"):
            return self.string()
        if c == "[":
            return self.array()
        if c == "{":
            return self.inline()
        j = self.i
        while j < len(self.text) and self.text[j] not in (",", "]", "}", "#", NL, chr(13)):
            j += 1
        token = self.text[self.i:j].strip(" " + chr(9))
        self.i = j
        if token == "":
            raise TomlError("missing value")
        if token in ("true", "false"):
            return token == "true"
        try:
            if token[:4].isdigit() and token[4:5] == "-" or token[2:3] == ":":
                return when(token)
            return number(token)
        except (ValueError, OverflowError):
            raise TomlError("invalid value")

    def array(self) -> List[Any]:
        self.i += 1
        items: List[Any] = []
        while True:
            self.blanks(True)
            if self.peek() == "]":
                self.i += 1
                return items
            items.append(self.value())
            self.blanks(True)
            if self.peek() == ",":
                self.i += 1
            elif self.peek() != "]":
                raise TomlError("invalid array")

    def inline(self) -> Dict[str, Any]:
        self.i += 1
        table: Dict[str, Any] = {}
        self.blanks(False)
        if self.peek() == "}":
            self.i += 1
            return table
        while True:
            path = self.key()
            self.equals()
            put(table, path, self.value())
            self.blanks(False)
            c = self.peek()
            self.i += 1
            if c == "}":
                return table
            if c != ",":
                raise TomlError("invalid inline table")


def parse(reader: Reader) -> Dict[str, Any]:
    text = reader.text
    root: Dict[str, Any] = {}
    current = root
    made: Set[int] = set()
    while True:
        reader.blanks(True)
        if reader.i >= len(text):
            return root
        if reader.peek() == "[":
            array = text.startswith("[[", reader.i)
            reader.i += 2 if array else 1
            path = reader.key()
            close = "]]" if array else "]"
            if not text.startswith(close, reader.i):
                raise TomlError("invalid table header")
            reader.i += len(close)
            current = open_table(root, path, array, made)
        else:
            path = reader.key()
            reader.equals()
            put(current, path, reader.value())
        reader.blanks(False)
        if reader.i < len(text) and text[reader.i] != NL:
            raise TomlError("unexpected text after a value")


def loads(text: str) -> Dict[str, Any]:
    reader = Reader(text)
    try:
        return parse(reader)
    except RecursionError:
        raise TomlError("nested too deeply")
    except TomlError as exc:
        raise TomlError("%s (at line %d)" % (exc, text.count(NL, 0, reader.i) + 1))
