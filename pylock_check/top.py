from typing import Any, Dict, List

from . import rules
from .entries import err, warn
from .model import Finding, show
from .packages import check_duplicates, check_package


def check_name(name: str) -> List[Finding]:
    plain = name == "pylock.toml"
    middle = name[len("pylock."):-len(".toml")] if name.startswith("pylock.") and name.endswith(".toml") else ""
    found: List[Finding] = []
    if not plain and not (len(name) > len("pylock..toml") and middle != "" and "." not in middle):
        found.append(err("file-name", "file", "the file name %s is not pylock.toml or pylock.NAME.toml" % show(name)))
    if name != name.lower():
        found.append(warn("file-name", "file", "the file name %s should be lowercase" % show(name)))
    return found


def strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def check_lock(name: str, doc: Dict[str, Any]) -> List[Finding]:
    found = check_name(name)
    version = doc.get("lock-version")
    if "lock-version" not in doc:
        found.append(err("lock-version", "lock-version", "lock-version is required"))
    elif not isinstance(version, str):
        found.append(err("lock-version", "lock-version", "lock-version must be a string"))
    elif version.split(".")[0] != rules.LOCK_VERSION.split(".")[0]:
        found.append(err("lock-version", "lock-version", "lock-version %s is a different major version than %s" % (show(version), rules.LOCK_VERSION)))
    elif version != rules.LOCK_VERSION:
        found.append(warn("lock-version", "lock-version", "lock-version %s is not %s, so unknown keys cannot be judged" % (show(version), rules.LOCK_VERSION)))
    if not isinstance(doc.get("created-by"), str):
        found.append(err("created-by", "created-by", "created-by is required and must be a string"))
    for key in ("extras", "dependency-groups", "default-groups"):
        if key in doc and not strings(doc[key]):
            found.append(err("top-level-type", key, "%s must be an array of strings" % key))
    if strings(doc.get("default-groups")) and strings(doc.get("dependency-groups")):
        for group in doc["default-groups"]:
            if group in doc["dependency-groups"]:
                found.append(warn("default-groups", "default-groups", "%s is in both default-groups and dependency-groups" % show(group)))
    for key in doc:
        if key not in rules.TOP_KEYS:
            found.append(warn("unknown-key", show(str(key)), "the key is not in the specification"))
    packages = doc.get("packages")
    if "packages" not in doc:
        found.append(err("packages", "packages", "packages is required"))
    elif not isinstance(packages, list) or not all(isinstance(p, dict) for p in packages):
        found.append(err("packages", "packages", "packages must be an array of tables"))
    elif not packages:
        found.append(err("packages", "packages", "packages must not be empty"))
    else:
        for i, pkg in enumerate(packages):
            found.extend(check_package(pkg, "packages[%d]" % i))
        found.extend(check_duplicates(packages))
    return found
