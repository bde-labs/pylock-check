from typing import Any, Dict, List, Optional

from . import rules
from .entries import check_entry, check_path, check_url, err, warn
from .model import Finding, show

SOURCES = ("vcs", "directory", "archive")


def normalize(name: str) -> str:
    out = ""
    for c in name.lower():
        if c in "-_.":
            if not out.endswith("-"):
                out += "-"
        else:
            out += c
    return out


def table_of(pkg: Dict[str, Any], key: str, where: str, found: List[Finding]) -> Optional[Dict[str, Any]]:
    value = pkg.get(key)
    if key in pkg and not isinstance(value, dict):
        found.append(err("source-shape", where + "." + key, "%s must be a table" % key))
        return None
    return value


def check_vcs(vcs: Dict[str, Any], where: str) -> List[Finding]:
    found: List[Finding] = []
    kind = vcs.get("type")
    if not isinstance(kind, str):
        found.append(err("vcs", where, "type is required and must be a string"))
    if ("url" in vcs) == ("path" in vcs):
        found.append(err("vcs", where, "exactly one of url or path is required"))
    commit = vcs.get("commit-id")
    if not isinstance(commit, str) or commit == "":
        found.append(err("vcs", where, "commit-id is required and must be a string"))
    elif kind == "git" and (len(commit) not in (40, 64) or any(c not in rules.HEX for c in commit)):
        found.append(err("commit-id", where + ".commit-id", "a git commit-id must be 40 or 64 lowercase hex characters, not %s" % show(commit)))
    found.extend(check_path(vcs.get("path"), where + ".path"))
    found.extend(check_url(vcs.get("url"), where + ".url", False))
    return found


def check_package(pkg: Dict[str, Any], where: str) -> List[Finding]:
    found: List[Finding] = []
    for key in pkg:
        if key not in rules.PACKAGE_KEYS:
            found.append(warn("unknown-key", where + "." + show(str(key)), "the key is not in the specification"))
    name = pkg.get("name")
    if not isinstance(name, str) or name == "":
        found.append(err("package-name", where, "name is required and must be a string"))
    elif normalize(name) != name:
        found.append(err("package-name", where + ".name", "the name %s is not normalized; use %s" % (show(name), show(normalize(name)))))
    vcs = table_of(pkg, "vcs", where, found)
    directory = table_of(pkg, "directory", where, found)
    archive = table_of(pkg, "archive", where, found)
    sdist = table_of(pkg, "sdist", where, found)
    wheels = pkg.get("wheels")
    if "wheels" in pkg and (not isinstance(wheels, list) or not all(isinstance(w, dict) for w in wheels)):
        found.append(err("source-shape", where + ".wheels", "wheels must be an array of tables"))
        wheels = None
    kinds = [k for k in SOURCES if isinstance(pkg.get(k), dict)] + (["sdist/wheels"] if sdist is not None or wheels is not None else [])
    if len(kinds) > 1:
        found.append(err("source-shape", where, "the package has more than one kind of source: %s" % ", ".join(kinds)))
    elif not kinds and not any(k in pkg for k in SOURCES + ("sdist", "wheels")):
        found.append(warn("source-shape", where, "the package has no source (vcs, directory, archive, sdist or wheels)"))
    if "version" in pkg and not isinstance(pkg["version"], str):
        found.append(err("version", where + ".version", "version must be a string"))
    if (vcs is not None or directory is not None) and "version" in pkg:
        found.append(err("version", where + ".version", "version must not be set when vcs or directory is used"))
    if (sdist is not None or wheels is not None) and "version" not in pkg:
        found.append(warn("version", where, "version should be set when sdist or wheels is used"))
    if vcs is not None:
        found.extend(check_vcs(vcs, where + ".vcs"))
    if directory is not None:
        if not isinstance(directory.get("path"), str):
            found.append(err("source-location", where + ".directory", "directory needs a path"))
        found.extend(check_path(directory.get("path"), where + ".directory.path"))
    if archive is not None:
        found.extend(check_entry(archive, where + ".archive", "archive"))
    if sdist is not None:
        found.extend(check_entry(sdist, where + ".sdist", "sdist"))
    for i, wheel in enumerate(wheels or []):
        found.extend(check_entry(wheel, "%s.wheels[%d]" % (where, i), "wheel"))
    return found


def check_duplicates(packages: List[Dict[str, Any]]) -> List[Finding]:
    found: List[Finding] = []
    for i, a in enumerate(packages):
        for j in range(i + 1, len(packages)):
            b = packages[j]
            if not isinstance(a.get("name"), str) or not isinstance(b.get("name"), str) or normalize(a["name"]) != normalize(b["name"]):
                continue
            same_version = isinstance(a.get("version"), str) and a.get("version") == b.get("version")
            no_markers = "marker" not in a and "marker" not in b
            if same_version or no_markers:
                why = "the same version" if same_version else "no marker on either"
                found.append(warn("ambiguous-package", "packages[%d]" % j, "packages[%d] and packages[%d] are both named %s with %s" % (i, j, show(normalize(a["name"])), why)))
    return found
