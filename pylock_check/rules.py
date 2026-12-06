import hashlib

MAX_BYTES = 1000000
USAGE = "error: expected FILE, or - with --name FILENAME"
LOCK_VERSION = "1.0"
TOP_KEYS = ("lock-version", "environments", "requires-python", "extras", "dependency-groups", "default-groups", "created-by", "packages", "tool")
PACKAGE_KEYS = ("name", "version", "marker", "requires-python", "dependencies", "vcs", "directory", "archive", "index", "sdist", "wheels", "attestation-identities", "tool")
HASH_LENGTHS = {
    "md5": 32, "sha1": 40, "sha224": 56, "sha256": 64, "sha384": 96, "sha512": 128,
    "sha3_224": 56, "sha3_256": 64, "sha3_384": 96, "sha3_512": 128, "blake2b": 128, "blake2s": 64,
}
GUARANTEED = frozenset(hashlib.algorithms_guaranteed)
SECURE = GUARANTEED - {"md5", "sha1"}
HEX = "0123456789abcdef"
ID_ORDER = (
    "file-name", "lock-version", "created-by", "packages", "top-level-type", "default-groups", "unknown-key",
    "package-name", "source-shape", "version", "vcs", "commit-id", "ambiguous-package",
    "source-location", "hashes", "hash-algorithm", "size", "upload-time", "file-extension",
    "path-escape", "url-scheme", "insecure-url", "url-credentials",
)
