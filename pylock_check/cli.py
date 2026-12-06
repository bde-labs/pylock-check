import sys
from typing import List, Optional, Tuple

from . import rules
from .model import render, show
from .tomlite import TomlError, loads
from .top import check_lock


def fail(line: str) -> int:
    sys.stderr.write(line + chr(10))
    return 2


def read(path: str) -> Optional[bytes]:
    try:
        if path == "-":
            return sys.stdin.buffer.read(rules.MAX_BYTES + 1)
        with open(path, "rb") as fh:
            return fh.read(rules.MAX_BYTES + 1)
    except OSError:
        return None


def parse_args(argv: List[str]) -> Optional[Tuple[str, str]]:
    name: Optional[str] = None
    rest: List[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--name":
            if name is not None or i + 1 >= len(argv) or argv[i + 1] == "":
                return None
            name = argv[i + 1]
            i += 2
        else:
            rest.append(argv[i])
            i += 1
    if len(rest) != 1 or rest[0] == "" or (rest[0].startswith("-") and rest[0] != "-"):
        return None
    if (rest[0] == "-") != (name is not None):
        return None
    if name is None:
        name = rest[0].replace(chr(92), "/").split("/")[-1]
    return rest[0], name


def main(argv: List[str]) -> int:
    args = parse_args(argv)
    if args is None:
        return fail(rules.USAGE)
    path, name = args
    blob = read(path)
    if blob is None:
        return fail("error: %s: cannot read the file" % show(path))
    if len(blob) > rules.MAX_BYTES:
        return fail("error: %s: the file is too large (limit is %d bytes)" % (show(path), rules.MAX_BYTES))
    try:
        doc = loads(blob.decode("utf-8"))
    except UnicodeDecodeError:
        return fail("error: %s: the file is not UTF-8 text" % show(path))
    except TomlError as exc:
        return fail("error: %s: not valid TOML: %s" % (show(path), show(str(exc), 100)))
    found = check_lock(name, doc)
    sys.stdout.write(render(found, rules.ID_ORDER))
    return 1 if any(f.severity == "error" for f in found) else 0


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
