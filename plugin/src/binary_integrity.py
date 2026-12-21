"""Does an installed binary carry a valid embedded signature? Standalone on purpose.

Stdlib only, Python 3.7+, and NO imports from the ``src`` package: ``src/__init__.py``
needs Python 3.10, and this runs from ``dist/run-hook.sh`` (through
``dist/verify_binary.py``) on machines whose ``python3`` is older -- macOS ships 3.9 --
before anything else of the plugin can be imported. ``src.binary_resolver`` uses it too,
so there is exactly one implementation and one key.

Trailer layout, written by scripts/sign-embedded.sh at the very end of the binary:

    <payload> <signature: N bytes> <N: 4 bytes, big-endian> <magic>

The signature (RSA-SHA256) covers <payload> only.
"""

import hashlib
import os
import subprocess
import tempfile

OPENSSL_TIMEOUT_SECONDS = 30

# The release signing key's public half. Hardcoded on purpose: it ships with the plugin,
# a different channel from install.sh and the binaries it verifies. SHA-256 of its DER
# form: c503d9b195d7ba3abc81759de4e6ed9a3cf6df6b64aca5011f2b6136a5f2b345.
SIGNING_PUBLIC_KEY = """-----BEGIN PUBLIC KEY-----
MIICIjANBgkqhkiG9w0BAQEFAAOCAg8AMIICCgKCAgEAn4GrxtJher6IBoMoq7od
JbiZ5ACLJvEKabwjz+XJFGzIhQUgYy/B2TbX0KuiLRxHnMn7pbRBa68yAB7CL5C5
eZiZLV6VwG9yayhOxXVCOsb3kBliJITkXYZLiPJ3yMvwarFm9ZuYbvN+Pfjrhy6s
yfYgnoTdTYoORTw3OJO/HU0yZEkNSe5tJ1CRws6sXBEJ9ylb1NZfewDGxRAnxtvg
eooPhbtAzBgJ9YpqQi4VLMXPRrTymypm6oF6bS8c+L54VDk37Xr6sTzX/nlq0EMR
Bpy/KGtJZQgceyx5qe2DIu2tvso2V7tRKhtoLhzLwP5IfXvTTeICM3zIDZTkUrIZ
98Vj0yW9rjsmGLIc0j5PTE8iS2jmI2VeVwsNb2/8SO0SHhlJ1YRnm442l26+VtAh
6io7TUyzfQ7mmVAAYMTjd/uq8lswut1Gv/eQ5AH+VJ4QSYIEMFRL8TnUsQf3qVXj
TL2lPz1k7GZlGgZMkt8QT0Gm10WCVr6yH6YpdXOeVIydLavEOXxf74PaYeO1zWvZ
9O7pCTR7ETQhN+50Xwpq2hEe+67eOwlYJ7yl5FQPtNdZqk0wXQs6b8Qy2n09UbUH
g9q9iIgMMKoomDGuhy7r4y0Ua0lFFh9QpA8/9k3/90+6z05IfP97hZKyk7po/Y41
vOipVXWeyt0DjfsGpSmBi/MCAwEAAQ==
-----END PUBLIC KEY-----
"""

TRAILER_MAGIC = b"CWPSIG01"
LEN_FIELD_BYTES = 4
MAX_SIGNATURE_BYTES = 1024
HASH_CHUNK_BYTES = 1 << 20

def read_trailer(path):
    """``(payload_length, signature)`` from the trailer at the end of ``path``, or None
    when there is no well-formed trailer. Raises OSError if the file cannot be read."""
    fixed = LEN_FIELD_BYTES + len(TRAILER_MAGIC)
    with open(str(path), "rb") as binary:
        size = binary.seek(0, os.SEEK_END)
        if size <= fixed:
            return None
        binary.seek(size - fixed)
        tail = binary.read(fixed)
        if tail[LEN_FIELD_BYTES:] != TRAILER_MAGIC:
            return None
        sig_len = int.from_bytes(tail[:LEN_FIELD_BYTES], "big")
        if not 1 <= sig_len <= MAX_SIGNATURE_BYTES or sig_len + fixed >= size:
            return None
        binary.seek(size - fixed - sig_len)
        return size - fixed - sig_len, binary.read(sig_len)


def verify(path, warn=None):
    """Whether ``path`` matches the signature embedded in it.

    True: verified against SIGNING_PUBLIC_KEY. False: it does not match, OR it has no
    well-formed embedded signature -- an unsigned binary is unverified, and treating that
    as "can't tell" would let anyone who replaces the binary also drop the trailer. None
    only when the check itself cannot run (no openssl, an unreadable or missing file).
    ``warn(message)``, when given, is told why a check failed or could not run.
    """
    warn = warn or (lambda message: None)
    path = str(path)
    if not os.path.isfile(path):
        return None
    try:
        trailer = read_trailer(path)
        if trailer is None:
            warn("%s has no embedded signature" % path)
            return False
        payload_length, signature = trailer
        digest = hashlib.sha256()
        with open(path, "rb") as binary:
            remaining = payload_length
            while remaining:
                chunk = binary.read(min(HASH_CHUNK_BYTES, remaining))
                if not chunk:
                    return False
                digest.update(chunk)
                remaining -= len(chunk)
    except OSError as exc:
        warn("could not read %s to verify it: %s" % (path, exc))
        return None
    with tempfile.TemporaryDirectory() as tmp:
        key_file, sig_file, digest_file = (os.path.join(tmp, n) for n in ("key.pub", "sig.bin", "digest.bin"))
        with open(key_file, "w") as handle:
            handle.write(SIGNING_PUBLIC_KEY)
        with open(sig_file, "wb") as handle:
            handle.write(signature)
        with open(digest_file, "wb") as handle:
            handle.write(digest.digest())
        try:
            result = subprocess.run(
                ["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", key_file,
                 "-in", digest_file, "-sigfile", sig_file, "-pkeyopt", "digest:sha256"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                timeout=OPENSSL_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            warn("could not run openssl to verify %s: %s" % (path, exc))
            return None
    return result.returncode == 0
