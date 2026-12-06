import contextlib
import io
import os
import sys
from typing import Any, List, Optional, Union
import unittest

from pylock_check import rules
from pylock_check.cli import main
from pylock_check.tomlite import TomlError, loads

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHA = "ab" * 32
SHA512 = "cd" * 64
COMMIT = "0123456789abcdef0123456789abcdef01234567"


def lines(*parts: str) -> str:
    return chr(10).join(parts) + chr(10)


# Built at runtime so the source text holds no user@host string.
AT = "@"

HEAD = lines('lock-version = "1.0"', 'created-by = "example-tool"', "")
LIB = lines(
    "[[packages]]", 'name = "example-lib"', 'version = "1.2.0"', "",
    "[packages.sdist]", 'name = "example_lib-1.2.0.tar.gz"', 'url = "https://files.example.com/example_lib-1.2.0.tar.gz"', "size = 12345", "upload-time = 2026-01-02T03:04:05Z", "",
    "[packages.sdist.hashes]", 'sha256 = "%s"' % SHA, "",
    "[[packages.wheels]]", 'name = "example_lib-1.2.0-py3-none-any.whl"', 'url = "https://files.example.com/example_lib-1.2.0-py3-none-any.whl"', "size = 23456", "upload-time = 2026-01-02T03:04:06+00:00", "",
    "[packages.wheels.hashes]", 'sha256 = "%s"' % SHA, "",
)
TWO = lines(
    "[[packages]]", 'name = "example-two"', 'version = "0.5.1"', "",
    "[[packages.wheels]]", 'name = "example_two-0.5.1-py3-none-any.whl"', 'path = "./wheels/example_two-0.5.1-py3-none-any.whl"', "",
    "[packages.wheels.hashes]", 'sha512 = "%s"' % SHA512, "",
)
VCS = lines("[[packages]]", 'name = "example-vcs"', "", "[packages.vcs]", 'type = "git"', 'url = "https://git.example.com/example-vcs.git"', 'commit-id = "%s"' % COMMIT, "")
DIRECTORY = lines("[[packages]]", 'name = "example-dir"', "", "[packages.directory]", 'path = "./example-dir"', "")


def wheel(name: str = "example_x-1.0-py3-none-any.whl", body: str = "", hashes: Optional[str] = None) -> str:
    return lines("[[packages]]", 'name = "example-x"', 'version = "1.0"', "", "[[packages.wheels]]", 'name = "%s"' % name, 'url = "https://files.example.com/x.whl"', body) + (lines("[packages.wheels.hashes]", 'sha256 = "%s"' % SHA, "") if hashes is None else hashes)


def run(argv: List[str], stdin: Optional[Union[str, bytes]] = None) -> List[Any]:
    out, err = io.StringIO(), io.StringIO()
    saved = sys.stdin
    if stdin is not None:
        raw = stdin if isinstance(stdin, bytes) else stdin.encode("utf-8")
        sys.stdin = io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8")
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
    finally:
        sys.stdin = saved
    return [code, out.getvalue(), err.getvalue()]


def lint(text: str, name: str = "pylock.toml") -> List[Any]:
    return run(["-", "--name", name], stdin=text)


def hits(result: List[Any]) -> List[str]:
    return [ln.split(": ")[0] for ln in result[1].splitlines() if not ln.startswith("findings:")]


def sample(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


class PylockTests(unittest.TestCase):
    def test_clean_multi_package_lock_exits_0(self) -> None:
        self.assertEqual(lint(HEAD + LIB + TWO), [0, "findings: 0 errors, 0 warnings" + chr(10), ""])

    def test_clean_vcs_and_directory_entries(self) -> None:
        self.assertEqual(lint(HEAD + VCS + DIRECTORY), [0, "findings: 0 errors, 0 warnings" + chr(10), ""])
        sixty_four = VCS.replace(COMMIT, "f" * 64)
        self.assertEqual(lint(HEAD + sixty_four)[0], 0)

    def test_bad_file_name(self) -> None:
        for name in ("lock.toml", "pylock.toml.bak", "pylock..toml", "pylock.a.b.toml"):
            self.assertEqual(hits(lint(HEAD + LIB, name)), ["file-name error file"], name)
        self.assertEqual(hits(lint(HEAD + LIB, "pylock.dev.toml")), [])
        self.assertEqual(hits(lint(HEAD + LIB, "pylock.Dev.toml")), ["file-name warn file"])
        self.assertEqual(hits(lint(HEAD + LIB, "PYLOCK.toml")), ["file-name error file", "file-name warn file"])

    def test_lock_version_2_0(self) -> None:
        got = lint(HEAD.replace("1.0", "2.0") + LIB)
        self.assertEqual(got[0], 1)
        self.assertEqual(hits(got), ["lock-version error lock-version"])
        self.assertIn("lock-version error lock-version: lock-version 2.0 is a different major version than 1.0", got[1])

    def test_lock_version_1_1(self) -> None:
        got = lint(HEAD.replace("1.0", "1.1") + LIB)
        self.assertEqual(got[0], 0)
        self.assertEqual(hits(got), ["lock-version warn lock-version"])
        self.assertIn("so unknown keys cannot be judged", got[1])

    def test_missing_created_by(self) -> None:
        got = lint(lines('lock-version = "1.0"') + LIB)
        self.assertEqual((got[0], hits(got)), (1, ["created-by error created-by"]))
        self.assertEqual(hits(lint(lines('lock-version = "1.0"', "created-by = 5") + LIB)), ["created-by error created-by"])

    def test_empty_packages(self) -> None:
        got = lint(HEAD + "packages = []" + chr(10))
        self.assertEqual((got[0], hits(got)), (1, ["packages error packages"]))
        self.assertIn("packages must not be empty", got[1])
        self.assertEqual(hits(lint(HEAD)), ["packages error packages"])
        self.assertEqual(hits(lint(HEAD + "packages = [1]" + chr(10))), ["packages error packages"])

    def test_non_normalized_name(self) -> None:
        got = lint(HEAD + LIB.replace('name = "example-lib"', 'name = "Example_Lib"'))
        self.assertEqual((got[0], hits(got)), (1, ["package-name error packages[0].name"]))
        self.assertIn("the name Example_Lib is not normalized; use example-lib", got[1])
        self.assertEqual(hits(lint(HEAD + LIB.replace("example-lib", "a..b__c"))), ["package-name error packages[0].name"])
        self.assertEqual(hits(lint(HEAD + LIB.replace('name = "example-lib"', "name = 5"))), ["package-name error packages[0]"])

    def test_vcs_plus_wheels_on_one_package(self) -> None:
        text = HEAD + lines("[[packages]]", 'name = "example-m"', "", "[packages.vcs]", 'type = "git"', 'url = "https://git.example.com/m.git"', 'commit-id = "%s"' % COMMIT, "", "[[packages.wheels]]", 'name = "m-1-py3-none-any.whl"', 'url = "https://files.example.com/m.whl"', "", "[packages.wheels.hashes]", 'sha256 = "%s"' % SHA, "")
        got = lint(text)
        self.assertEqual(got[0], 1)
        self.assertIn("source-shape error packages[0]: the package has more than one kind of source: vcs, sdist/wheels", got[1])

    def test_archive_plus_sdist(self) -> None:
        text = HEAD + lines("[[packages]]", 'name = "example-a"', "", "[packages.archive]", 'url = "https://files.example.com/a.tar.gz"', "", "[packages.archive.hashes]", 'sha256 = "%s"' % SHA, "", "[packages.sdist]", 'url = "https://files.example.com/a.tar.gz"', "", "[packages.sdist.hashes]", 'sha256 = "%s"' % SHA, "")
        got = lint(text)
        self.assertEqual(got[0], 1)
        self.assertIn("source-shape error packages[0]: the package has more than one kind of source: archive, sdist/wheels", got[1])

    def test_vcs_with_both_url_and_path(self) -> None:
        got = lint(HEAD + VCS.replace('type = "git"', 'type = "git"' + chr(10) + 'path = "./local"'))
        self.assertEqual((got[0], hits(got)), (1, ["vcs error packages[0].vcs"]))
        self.assertIn("exactly one of url or path is required", got[1])

    def test_vcs_with_7_character_commit(self) -> None:
        got = lint(HEAD + VCS.replace(COMMIT, "0123456"))
        self.assertEqual((got[0], hits(got)), (1, ["commit-id error packages[0].vcs.commit-id"]))
        self.assertIn("a git commit-id must be 40 or 64 lowercase hex characters, not 0123456", got[1])
        self.assertEqual(hits(lint(HEAD + VCS.replace(COMMIT, COMMIT.upper()))), ["commit-id error packages[0].vcs.commit-id"])
        self.assertEqual(hits(lint(HEAD + VCS.replace('"git"', '"hg"').replace(COMMIT, "r42"))), [])

    def test_version_on_directory_entry(self) -> None:
        got = lint(HEAD + DIRECTORY.replace('name = "example-dir"', 'name = "example-dir"' + chr(10) + 'version = "1.0"'))
        self.assertEqual((got[0], hits(got)), (1, ["version error packages[0].version"]))
        self.assertIn("version must not be set when vcs or directory is used", got[1])
        self.assertEqual(hits(lint(HEAD + VCS.replace('name = "example-vcs"', 'name = "example-vcs"' + chr(10) + 'version = "1"'))), ["version error packages[0].version"])

    def test_wheel_with_no_hashes(self) -> None:
        got = lint(HEAD + wheel(hashes=""))
        self.assertEqual((got[0], hits(got)), (1, ["hashes error packages[0].wheels[0]"]))
        self.assertIn("hashes is required", got[1])

    def test_empty_hashes_table(self) -> None:
        got = lint(HEAD + wheel(hashes=lines("[packages.wheels.hashes]", "")))
        self.assertEqual((got[0], hits(got)), (1, ["hashes error packages[0].wheels[0].hashes"]))
        self.assertIn("hashes must be a non-empty table", got[1])

    def test_md5_only_hash_table(self) -> None:
        got = lint(HEAD + wheel(hashes=lines("[packages.wheels.hashes]", 'md5 = "%s"' % ("ab" * 16), "")))
        self.assertEqual((got[0], hits(got)), (0, ["hash-algorithm warn packages[0].wheels[0].hashes"]))
        sha1 = lint(HEAD + wheel(hashes=lines("[packages.wheels.hashes]", 'sha1 = "%s"' % ("ab" * 20), "")))
        self.assertEqual((sha1[0], hits(sha1)), (0, ["hash-algorithm warn packages[0].wheels[0].hashes"]))
        mixed = lint(HEAD + wheel(hashes=lines("[packages.wheels.hashes]", 'md5 = "%s"' % ("ab" * 16), 'sha256 = "%s"' % SHA, "")))
        self.assertEqual(hits(mixed), [])

    def test_sha256_value_of_the_wrong_length(self) -> None:
        got = lint(HEAD + wheel(hashes=lines("[packages.wheels.hashes]", 'sha256 = "%s"' % ("ab" * 31), "")))
        self.assertEqual((got[0], hits(got)), (1, ["hashes error packages[0].wheels[0].hashes.sha256"]))
        self.assertIn("a sha256 hash has 64 hex characters, not 62", got[1])

    def test_hash_algorithm_names(self) -> None:
        upper = lint(HEAD + wheel(hashes=lines("[packages.wheels.hashes]", 'SHA256 = "%s"' % SHA, "")))
        self.assertEqual((upper[0], hits(upper)), (0, ["hash-algorithm warn packages[0].wheels[0].hashes"]))
        unknown = lint(HEAD + wheel(hashes=lines("[packages.wheels.hashes]", 'sha256 = "%s"' % SHA, 'whirlpool = "00"', "")))
        self.assertEqual(hits(unknown), ["hash-algorithm warn packages[0].wheels[0].hashes"])

    def test_naive_upload_time(self) -> None:
        got = lint(HEAD + wheel(body="upload-time = 2026-01-02T03:04:05"))
        self.assertEqual((got[0], hits(got)), (1, ["upload-time error packages[0].wheels[0].upload-time"]))
        self.assertIn("upload-time has no UTC offset; write it with Z or +00:00", got[1])

    def test_upload_time_with_plus_five_hours(self) -> None:
        got = lint(HEAD + wheel(body="upload-time = 2026-01-02T03:04:05+05:00"))
        self.assertEqual((got[0], hits(got)), (1, ["upload-time error packages[0].wheels[0].upload-time"]))
        self.assertIn("upload-time has the offset +05:00; it must be UTC (Z or +00:00)", got[1])
        west = lint(HEAD + wheel(body="upload-time = 2026-01-02T03:04:05-03:30"))
        self.assertIn("the offset -03:30", west[1])

    def test_wheel_named_x_tar_gz(self) -> None:
        got = lint(HEAD + wheel(name="x.tar.gz"))
        self.assertEqual((got[0], hits(got)), (1, ["file-extension error packages[0].wheels[0]"]))
        self.assertIn("the wheel file name x.tar.gz does not end in .whl", got[1])

    def test_relative_path_that_leaves_the_folder(self) -> None:
        got = lint(HEAD + TWO.replace("./wheels/", "../wheels/"))
        self.assertEqual((got[0], hits(got)), (0, ["path-escape warn packages[0].wheels[0].path"]))
        self.assertEqual(hits(lint(HEAD + TWO.replace("./wheels/", "wheels/../other/"))), [])
        self.assertEqual(hits(lint(HEAD + TWO.replace("./wheels/", "a/../../b/"))), ["path-escape warn packages[0].wheels[0].path"])

    def test_absolute_paths(self) -> None:
        for path in ("/tmp/x.whl", "C:/x.whl", "c:" + chr(92) + "x.whl", chr(92) + "share" + chr(92) + "x.whl"):
            text = HEAD + TWO.replace('path = "./wheels/example_two-0.5.1-py3-none-any.whl"', "path = '%s'" % path)
            self.assertEqual(hits(lint(text)), ["path-escape warn packages[0].wheels[0].path"], path)
        up = HEAD + DIRECTORY.replace("./example-dir", "../example-dir")
        self.assertEqual(hits(lint(up)), ["path-escape warn packages[0].directory.path"])
        vcs = HEAD + VCS.replace('url = "https://git.example.com/example-vcs.git"', 'path = "/srv/repo"')
        self.assertEqual(hits(lint(vcs)), ["path-escape warn packages[0].vcs.path"])

    def test_file_url_scheme(self) -> None:
        got = lint(HEAD + LIB.replace("https://files.example.com/example_lib-1.2.0-py3-none-any.whl", "file:///tmp/example.whl"))
        self.assertEqual((got[0], hits(got)), (0, ["url-scheme warn packages[0].wheels[0].url"]))
        self.assertIn("the url scheme file is not https or http", got[1])

    def test_url_with_credentials(self) -> None:
        text = HEAD + LIB.replace("https://files.example.com/example_lib-1.2.0-py3-none-any.whl", "https://deploy:s3cr3t" + AT + "files.example.com/x.whl")
        got = lint(text)
        self.assertEqual((got[0], hits(got)), (1, ["url-credentials error packages[0].wheels[0].url"]))
        self.assertIn("embedded credentials (host files.example.com)", got[1])
        self.assertNotIn("s3cr3t", got[1])
        self.assertNotIn("deploy", got[1])
        vcs = lint(HEAD + VCS.replace("https://git.example.com", "https://token" + AT + "git.example.com"))
        self.assertEqual(hits(vcs), ["url-credentials error packages[0].vcs.url"])

    def test_two_same_name_entries_with_no_markers(self) -> None:
        got = lint(HEAD + LIB + LIB.replace("1.2.0", "1.3.0"))
        self.assertEqual((got[0], hits(got)), (0, ["ambiguous-package warn packages[1]"]))
        self.assertIn("packages[0] and packages[1] are both named example-lib with no marker on either", got[1])

    def test_summary_counts_follow_the_id_order(self) -> None:
        text = lines('lock-version = "2.0"', "colour = 1", "") + LIB.replace("https://files.example.com/example_lib-1.2.0.tar.gz", "http://files.example.com/example_lib-1.2.0.tar.gz")
        got = lint(text, "lock.toml")
        self.assertEqual(got[1].splitlines()[-1], "findings: 3 errors, 2 warnings (file-name 1, lock-version 1, created-by 1, unknown-key 1, insecure-url 1)")
        self.assertEqual(got[0], 1)

    def test_committed_samples(self) -> None:
        expected = {"pylock.toml": 0, "pylock.clean-vcs.toml": 0, "pylock.problems.toml": 1, "pylock.paths.toml": 1, "pylock.bad-syntax.toml": 2}
        for name, code in expected.items():
            self.assertEqual(run([sample(name)])[0], code, name)
        self.assertEqual(run([sample("pylock.toml")]), [0, "findings: 0 errors, 0 warnings" + chr(10), ""])
        names = sorted(os.listdir(os.path.join(ROOT, "samples")))
        self.assertEqual(names, sorted(expected))

    def test_toml_syntax_error_exits_2(self) -> None:
        code, out, err = run([sample("pylock.bad-syntax.toml")])
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.startswith("error: "))
        self.assertIn("not valid TOML", err)
        self.assertEqual(err.count(chr(10)), 1)

    def test_non_utf8_and_oversized_input_exit_2(self) -> None:
        raw = run(["-", "--name", "pylock.toml"], stdin=bytes([255, 254, 0]))
        self.assertEqual(raw, [2, "", "error: -: the file is not UTF-8 text" + chr(10)])
        big = run(["-", "--name", "pylock.toml"], stdin=" " * (rules.MAX_BYTES + 1))
        self.assertEqual(big, [2, "", "error: -: the file is too large (limit is 1000000 bytes)" + chr(10)])

    def test_usage_and_unreadable_file_exit_2(self) -> None:
        for argv in ([], ["a", "b"], ["--bogus"], [""], ["-"], ["--name", "pylock.toml"], ["--name", "x", "file.toml"], ["-", "--name"], ["-", "--name", ""], ["-", "--name", "a", "--name", "b"]):
            self.assertEqual(run(argv), [2, "", rules.USAGE + chr(10)], str(argv))
        code, out, err = run(["no" + chr(233) + "/missing.toml"])
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "error: no?/missing.toml: cannot read the file" + chr(10))

    def test_toml_reader_reads_the_subset_lock_files_use(self) -> None:
        text = lines('top = [1, "two", true,', "  { x = 'three' },", "]  # comment", 'q."k" = "t' + chr(92) + 'tu"', "[t.u]", "n = -1_000", "f = 2.5", "d = 2026-01-02", "[[t.v]]", "w = 07:30:00", "[[t.v]]", "w = 2026-01-02 03:04:05.5-07:00")
        got = loads(text)
        self.assertEqual(got["top"], [1, "two", True, {"x": "three"}])
        self.assertEqual(got["q"], {"k": "t" + chr(9) + "u"})
        self.assertEqual((got["t"]["u"]["n"], got["t"]["u"]["f"], str(got["t"]["u"]["d"])), (-1000, 2.5, "2026-01-02"))
        self.assertEqual([str(v["w"]) for v in got["t"]["v"]], ["07:30:00", "2026-01-02 03:04:05.500000-07:00"])

    def test_toml_reader_rejects_bad_input(self) -> None:
        bad = ["a = ", "a = [1", 'a = "x', "[a]" + chr(10) + "[a]", "a = 1" + chr(10) + "a = 2", "a = 01", "a = 2026-13-01", 'a = """x"""', "a = 1 b = 2", 'a = "' + chr(92) + 'q"', "a = {b = 1", "[a"]
        for text in bad:
            with self.assertRaises(TomlError, msg=text):
                loads(text)


if __name__ == "__main__":
    unittest.main()
