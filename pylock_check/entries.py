import datetime
from typing import Any, Dict, List
from urllib.parse import urlsplit

from . import rules
from .model import Finding, show


def err(check: str, where: str, message: str) -> Finding:
    return Finding(check, "error", where, message)


def warn(check: str, where: str, message: str) -> Finding:
    return Finding(check, "warn", where, message)


def segments(path: str) -> List[str]:
    return path.replace(chr(92), "/").split("/")


def escapes(path: str) -> bool:
    if path.startswith("/") or path.startswith(chr(92)) or (len(path) >= 2 and path[0].isalpha() and path[1] == ":"):
        return True
    depth = 0
    for part in segments(path):
        if part == "..":
            depth -= 1
            if depth < 0:
                return True
        elif part not in ("", "."):
            depth += 1
    return False


def check_path(path: Any, where: str) -> List[Finding]:
    if not isinstance(path, str):
        return []
    if escapes(path):
        return [warn("path-escape", where, "path %s is absolute or leaves the folder of the lock file" % show(path))]
    return []


def check_url(url: Any, where: str, kind_checks: bool) -> List[Finding]:
    if not isinstance(url, str):
        return []
    try:
        parts = urlsplit(url)
        host = parts.hostname
        userinfo = "@" in parts.netloc
    except ValueError:
        return [warn("url-scheme", where, "the url cannot be read")] if kind_checks else []
    found: List[Finding] = []
    if kind_checks:
        if parts.scheme.lower() == "http":
            found.append(warn("insecure-url", where, "the url uses http, not https (host %s)" % show(host or "")))
        elif parts.scheme.lower() != "https":
            found.append(warn("url-scheme", where, "the url scheme %s is not https or http" % show(parts.scheme)))
    if userinfo:
        found.append(err("url-credentials", where, "the url has embedded credentials (host %s); the credential text is not shown" % show(host or "")))
    return found


def file_name(entry: Dict[str, Any]) -> str:
    name = entry.get("name")
    if isinstance(name, str):
        return name
    url, path = entry.get("url"), entry.get("path")
    if isinstance(url, str):
        try:
            return urlsplit(url).path.split("/")[-1]
        except ValueError:
            return ""
    if isinstance(path, str):
        return segments(path)[-1]
    return ""


def check_hashes(entry: Dict[str, Any], where: str) -> List[Finding]:
    hashes = entry.get("hashes")
    here = where + ".hashes"
    if "hashes" not in entry:
        return [err("hashes", where, "hashes is required")]
    if not isinstance(hashes, dict) or not hashes:
        return [err("hashes", here, "hashes must be a non-empty table")]
    found: List[Finding] = []
    secure = False
    for key, value in hashes.items():
        algo = key.lower()
        if key != algo:
            found.append(warn("hash-algorithm", here, "the algorithm name %s should be lowercase" % show(key)))
        if algo not in rules.GUARANTEED:
            found.append(warn("hash-algorithm", here, "the algorithm %s is not in hashlib.algorithms_guaranteed" % show(key)))
        elif algo in rules.SECURE:
            secure = True
        if not isinstance(value, str):
            found.append(err("hashes", here + "." + show(key), "the hash value must be a string"))
            continue
        if value == "" or any(c not in rules.HEX for c in value.lower()):
            found.append(err("hashes", here + "." + show(key), "the hash value is not hex"))
        elif algo in rules.HASH_LENGTHS and len(value) != rules.HASH_LENGTHS[algo]:
            found.append(err("hashes", here + "." + show(key), "a %s hash has %d hex characters, not %d" % (algo, rules.HASH_LENGTHS[algo], len(value))))
    if not secure:
        found.append(warn("hash-algorithm", here, "no secure algorithm from hashlib.algorithms_guaranteed (md5 and sha1 alone are weak); sha256 is recommended"))
    return found


def check_time(entry: Dict[str, Any], where: str) -> List[Finding]:
    if "upload-time" not in entry:
        return []
    value = entry["upload-time"]
    here = where + ".upload-time"
    if not isinstance(value, datetime.datetime):
        return [err("upload-time", here, "upload-time must be a TOML date-time")]
    offset = value.utcoffset()
    if offset is None:
        return [err("upload-time", here, "upload-time has no UTC offset; write it with Z or +00:00")]
    if offset != datetime.timedelta(0):
        minutes = int(offset.total_seconds()) // 60
        text = "%s%02d:%02d" % ("+" if minutes >= 0 else "-", abs(minutes) // 60, abs(minutes) % 60)
        return [err("upload-time", here, "upload-time has the offset %s; it must be UTC (Z or +00:00)" % text)]
    return []


def check_entry(entry: Dict[str, Any], where: str, kind: str) -> List[Finding]:
    found: List[Finding] = []
    url, path = entry.get("url"), entry.get("path")
    if "url" not in entry and "path" not in entry:
        found.append(err("source-location", where, "%s needs a url or a path" % kind))
    for key, value in (("url", url), ("path", path)):
        if key in entry and not isinstance(value, str):
            found.append(err("source-location", where + "." + key, "%s must be a string" % key))
    found.extend(check_hashes(entry, where))
    size = entry.get("size")
    if "size" in entry and (not isinstance(size, int) or isinstance(size, bool) or size < 0):
        found.append(err("size", where + ".size", "size must be a non-negative integer"))
    found.extend(check_time(entry, where))
    name = file_name(entry)
    if name != "" and kind == "wheel" and not name.endswith(".whl"):
        found.append(err("file-extension", where, "the wheel file name %s does not end in .whl" % show(name)))
    if name != "" and kind == "sdist" and not (name.endswith(".tar.gz") or name.endswith(".zip")):
        found.append(warn("file-extension", where, "the sdist file name %s should end in .tar.gz or .zip" % show(name)))
    found.extend(check_path(path, where + ".path"))
    found.extend(check_url(url, where + ".url", True))
    return found
