#!/usr/bin/env python3
"""Exit 0 if the binary's embedded signature verifies, 1 if it does not, 2 if that cannot
be decided (no openssl, unreadable file). Used by run-hook.sh before it runs the
hookrunner, so it is stdlib only, Python 3.7+, and loads src/binary_integrity.py BY PATH:
importing the ``src`` package would need Python 3.10 (see binary_integrity's docstring).

    verify_binary.py <binary>
"""
import importlib.util
import os
import sys


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("usage: verify_binary.py <binary>\n")
        return 2
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "binary_integrity", os.path.join(here, os.pardir, "src", "binary_integrity.py"))
    integrity = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(integrity)
    verdict = integrity.verify(argv[1], warn=lambda message: sys.stderr.write(message + "\n"))
    return {True: 0, False: 1}.get(verdict, 2)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
