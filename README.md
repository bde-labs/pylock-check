# pylock-check

Lint a PEP 751 `pylock.toml` lock file for missing keys, unhashed downloads, unpinned git sources, escaping paths and non-UTC times.

[![Checks](https://github.com/bde-labs/pylock-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/pylock-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/pylock-check pylock-check pylock.toml

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/pylock-check
pylock-check pylock.toml

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/pylock-check.git && cd pylock-check
python3 -B -m pylock_check samples/pylock.toml
python3 -B -m pylock_check samples/pylock.problems.toml
bash check
```

Output of `python3 -B -m pylock_check samples/pylock.problems.toml` (exit code 1):

```text
created-by error created-by: created-by is required and must be a string
size error packages[0].sdist.size: size must be a non-negative integer
file-extension error packages[0].wheels[0]: the wheel file name example_lib-1.2.0.tar.gz does not end in .whl
package-name error packages[1].name: the name Example_VCS is not normalized; use example-vcs
commit-id error packages[1].vcs.commit-id: a git commit-id must be 40 or 64 lowercase hex characters, not 0123456
version warn packages[2]: version should be set when sdist or wheels is used
hashes error packages[2].wheels[0]: hashes is required
upload-time error packages[2].wheels[0].upload-time: upload-time has no UTC offset; write it with Z or +00:00
findings: 7 errors, 1 warnings (created-by 1, package-name 1, version 1, commit-id 1, hashes 1, size 1, upload-time 1, file-extension 1)
```

A small offline linter for one `pylock.toml` file (the standard Python lock file, PEP 751). It lists what is wrong with how the file is written: a missing key, a package with two kinds of source, a download with no hash, a git source with no exact commit, a path that leaves the lock file's folder, or a time that is not in UTC. It only reads the file and never opens a path or address named inside it.

## What a clean result means

- This checks how a lock file is written. It does not install, download, resolve, evaluate environment markers, verify hashes against files, or check for vulnerabilities. A clean result does not mean a package is safe.
- It was written against the specification at `https://packaging.python.org/en/latest/specifications/pylock-toml/` (`pypa/packaging.python.org`, last commit `357c26b4c62e0682de2fafe48589fad8519084c2`, 2026-11-18) and the pip changelog as of pip 26.3 (2026-11-02).
- `error` is a MUST rule of the specification or, for `url-credentials`, a rule this tool adds on purpose (the specification does not forbid credentials in a URL). `warn` is a SHOULD rule or a safety rule of this tool.
- Not checked: the JSON schemas, environment-marker syntax, `requires-python` specifiers, `[[packages.dependencies]]` and attestations.
- It needs Python 3.9 or newer. It reads TOML with its own small reader (`tomlite.py`: tables, arrays of tables, strings on one line, numbers, booleans, dates, arrays and inline tables), so a file that uses multi-line strings is reported as a syntax error, and some invalid TOML is accepted.
- All samples are invented: made-up package names, `example.com` hosts, the documentation address `192.0.2.10` and made-up hashes.

## Run

From this folder: `python3 -B -m pylock_check FILE` (the file name is taken from the path), or `python3 -B -m pylock_check - --name pylock.toml` to read standard input under a given file name (`--name` is required with `-` and not allowed otherwise). `bash check` runs the unit tests and the committed samples, offline.

## Output and exit codes

One line per finding, `CHECK-ID SEVERITY WHERE: message` (WHERE is a dotted path such as `packages[2].wheels[0]`), then `findings: E errors, W warnings (CHECK-ID count, ...)`. Exit 1 if any finding is an error, else 0. Exit 2, with one line on standard error and nothing on standard output, for a TOML syntax error, a file that is not UTF-8, unreadable or over 1,000,000 bytes, and a bad command line. Credentials in a URL are never printed, only the host.

## Checks

| Check id | Severity | Meaning |
|---|---|---|
| `file-name` | error, warn | The name is not `pylock.toml` or `pylock.NAME.toml` (error); it is not lowercase (warn). |
| `lock-version` | error, warn | Missing, not a string or another major version than `1.0` (error); another `1.x` (warn: unknown keys cannot be judged). |
| `created-by` | error | Missing or not a string. |
| `packages` | error | Missing, not an array of tables, or empty. |
| `top-level-type` | error | `extras`, `dependency-groups` or `default-groups` is not an array of strings. |
| `default-groups` | warn | A name in `default-groups` is also in `dependency-groups`. |
| `unknown-key` | warn | A key at the top level or in a package that the specification does not list (`tool` tables are free-form). |
| `package-name` | error | Missing, not a string, or not normalized (lowercase, runs of `-`, `_` and `.` collapsed to `-`). |
| `source-shape` | error, warn | More than one of `vcs`, `directory`, `archive` and `sdist`/`wheels` (error; sdist with wheels is one kind); a source of the wrong type (error); no source at all (warn). |
| `version` | error, warn | A version with `vcs` or `directory`, or not a string (error); no version with `sdist` or `wheels` (warn). |
| `vcs` | error | `type` or `commit-id` missing, or not exactly one of `url` and `path`. |
| `commit-id` | error | A git `commit-id` that is not 40 or 64 lowercase hex characters. |
| `ambiguous-package` | warn | Two entries with the same name and the same version, or the same name with no `marker` on either. |
| `source-location` | error | A `directory` without `path`, or an archive, sdist or wheel without `url` or `path`, or one that is not a string. |
| `hashes` | error | `hashes` missing, empty, not a table, a value that is not a string, not hex or the wrong length for its algorithm. |
| `hash-algorithm` | warn | A name that is not lowercase or not in `hashlib.algorithms_guaranteed`; no secure algorithm (`md5` and `sha1` alone are weak). |
| `size` | error | Not a non-negative integer. |
| `upload-time` | error | Not a TOML date-time, or without a UTC offset of `Z` or `+00:00`. |
| `file-extension` | error, warn | A wheel file name not ending in `.whl` (error); an sdist name not ending in `.tar.gz` or `.zip` (warn). The name comes from `name`, else the last part of `url` or `path`. |
| `path-escape` | warn | A `path` that is absolute (starts with a slash or backslash, or a drive letter) or that leaves the lock file's folder after `..` segments are resolved. |
| `url-scheme` | warn | An archive, sdist or wheel `url` whose scheme is not `https` or `http`. |
| `insecure-url` | warn | The `url` uses `http`. |
| `url-credentials` | error | A `url` (also a `vcs` url) with `user:password@` in it. |

## Contributing

Bug reports and new synthetic lock files (other installers' output, spec edge cases) are welcome. Open an issue at https://github.com/bde-labs/pylock-check/issues or start a conversation at https://github.com/bde-labs/pylock-check/discussions. Run `bash check` before you send a pull request.
