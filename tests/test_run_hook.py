"""dist/run-hook.sh: runs the installed hookrunner for THIS plugin's version, else the source."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

RUN_HOOK = Path(__file__).resolve().parent.parent / "plugin" / "dist" / "run-hook.sh"


PLUGIN = RUN_HOOK.parent.parent
SIGN_SCRIPT = PLUGIN.parent / "scripts" / "sign-embedded.sh"


@pytest.fixture
def env(tmp_path):
    root = tmp_path / "plugin"
    (root / ".claude-plugin").mkdir(parents=True)
    (root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"version": "1.2.0"}))
    # Source fallback: `python3 -m hooks <handler>` run from the plugin root.
    (root / "hooks").mkdir()
    (root / "hooks" / "__init__.py").write_text("")
    (root / "hooks" / "__main__.py").write_text("import sys; print('source', *sys.argv[1:])\n")
    # The verifier run-hook.sh calls before it runs a hookrunner, with a THROWAWAY key in
    # place of the hardcoded release key (the real script runs; only the key is swapped).
    (root / "dist").mkdir()
    (root / "src").mkdir()
    shutil.copy(PLUGIN / "dist" / "verify_binary.py", root / "dist" / "verify_binary.py")
    priv = tmp_path / "signing.pem"
    subprocess.run(["openssl", "genrsa", "-out", str(priv), "2048"], check=True, capture_output=True)
    pub = subprocess.run(["openssl", "rsa", "-in", str(priv), "-pubout"], check=True,
                         capture_output=True, text=True).stdout
    text = (PLUGIN / "src" / "binary_integrity.py").read_text()
    start = text.index('SIGNING_PUBLIC_KEY = """') + len('SIGNING_PUBLIC_KEY = """')
    (root / "src" / "binary_integrity.py").write_text(text[:start] + pub + text[text.index('"""', start):])
    versions = tmp_path / "versions"
    versions.mkdir()
    return {
        "root": root,
        "versions": versions,
        "priv": priv,
        "data": tmp_path / "data",
        "env": {
            "PATH": os.environ["PATH"],
            "HOME": str(tmp_path / "home"),
            "CLAUDE_PLUGIN_ROOT": str(root),
            "CLAUDE_PLUGIN_DATA": str(tmp_path / "data"),
            "CWPILOT_VERSIONS_DIR": str(versions),
        },
    }


def _fake_hookrunner(env, directory: Path, label: str, sign: bool = True) -> Path:
    binary = directory / "hookrunner"
    directory.mkdir(parents=True)
    binary.write_text(f"#!/bin/sh\necho {label} \"$@\"\nexit 0\n")  # a signed script must stop before its trailer
    binary.chmod(0o755)
    if sign:
        subprocess.run(["bash", str(SIGN_SCRIPT), str(binary), str(env["priv"])],
                       check=True, capture_output=True)
    return binary


def _run(env, *args, extra=None):
    full = {**env["env"], **(extra or {})}
    return subprocess.run(["bash", str(RUN_HOOK), *args], env=full, capture_output=True, text=True)


def test_runs_the_hookrunner_installed_for_the_plugin_version(env):
    _fake_hookrunner(env, env["versions"] / "hookrunner-v1.2.0", "binary")
    result = _run(env, "handler_bash", "--x")
    assert result.stdout.strip() == "binary handler_bash --x"


def test_a_hookrunner_of_another_version_is_not_used(env):
    _fake_hookrunner(env, env["versions"] / "hookrunner-v1.1.0", "binary")
    result = _run(env, "handler_bash")
    assert result.stdout.strip() == "source handler_bash"


def test_falls_back_to_source_when_nothing_is_installed(env):
    assert _run(env, "handler_stop").stdout.strip() == "source handler_stop"


def test_a_non_executable_hookrunner_falls_back_to_source(env):
    _fake_hookrunner(env, env["versions"] / "hookrunner-v1.2.0", "binary").chmod(0o644)
    assert _run(env, "handler_stop").stdout.strip() == "source handler_stop"


def test_path_and_override_are_never_consulted(env, tmp_path):
    decoy = _fake_hookrunner(env, tmp_path / "decoy", "decoy")
    result = _run(env, "handler_stop", extra={
        "PATH": f"{decoy.parent}:{os.environ['PATH']}", "HOOKRUNNER_BIN": str(decoy)})
    assert result.stdout.strip() == "source handler_stop"


def test_codex_reads_its_own_manifest_first(env):
    (env["root"] / ".codex-plugin").mkdir()
    (env["root"] / ".codex-plugin" / "plugin.json").write_text(json.dumps({"version": "1.2.1"}))
    _fake_hookrunner(env, env["versions"] / "hookrunner-v1.2.1", "codex-binary")
    result = _run(env, "handler_stop", extra={"CWPILOT_AGENT_PROVIDER": "codex"})
    assert result.stdout.strip() == "codex-binary handler_stop"


def test_unset_plugin_root_is_an_error(env):
    full = {k: v for k, v in env["env"].items() if k != "CLAUDE_PLUGIN_ROOT"}
    result = subprocess.run(["bash", str(RUN_HOOK), "handler_stop"], env=full, capture_output=True, text=True)
    assert result.returncode == 1 and "unset" in result.stderr


HOOKRUNNER_DIR = "hookrunner-v1.2.0"


def test_an_unsigned_hookrunner_is_not_run_the_source_runs_instead(env):
    _fake_hookrunner(env, env["versions"] / HOOKRUNNER_DIR, "binary", sign=False)
    assert _run(env, "handler_bash").stdout.strip() == "source handler_bash"


def test_a_tampered_hookrunner_is_not_run(env):
    binary = _fake_hookrunner(env, env["versions"] / HOOKRUNNER_DIR, "binary")
    data = bytearray(binary.read_bytes())
    data[20] ^= 0x01
    binary.write_bytes(bytes(data))
    binary.chmod(0o755)
    assert _run(env, "handler_bash").stdout.strip() == "source handler_bash"


def test_a_signed_hookrunner_runs_and_the_hook_input_still_reaches_it(env, tmp_path):
    binary = env["versions"] / HOOKRUNNER_DIR / "hookrunner"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\ncat\nexit 0\n")  # echoes the hook JSON it is given on stdin
    binary.chmod(0o755)
    subprocess.run(["bash", str(SIGN_SCRIPT), str(binary), str(env["priv"])], check=True, capture_output=True)
    result = subprocess.run(["bash", str(RUN_HOOK), "handler_bash"], env=env["env"],
                            input='{"x": 1}', capture_output=True, text=True)
    assert result.stdout == '{"x": 1}', "the verifier must not consume the hook's stdin"


def test_a_good_result_is_cached_until_the_file_changes(env):
    binary = _fake_hookrunner(env, env["versions"] / HOOKRUNNER_DIR, "binary")
    assert _run(env, "h").stdout.strip() == "binary h"
    assert (env["data"] / "hookrunner-verified").is_file()
    # Break the verifier: a cache hit must not need it.
    (env["root"] / "dist" / "verify_binary.py").write_text("raise SystemExit(1)\n")
    assert _run(env, "h").stdout.strip() == "binary h"
    # Any change to the file invalidates the cache, so it is verified (and now refused).
    binary.write_bytes(binary.read_bytes() + b"# changed\n")
    assert _run(env, "h").stdout.strip() == "source h"


def test_when_the_check_cannot_run_the_hookrunner_runs(env):
    """No python3 to verify with is "can't tell", the same fail-soft rule as cwpilot."""
    _fake_hookrunner(env, env["versions"] / HOOKRUNNER_DIR, "binary", sign=False)
    result = _run(env, "h", extra={"CWPILOT_PYTHON": "/nonexistent/python3"})
    assert result.stdout.strip() == "binary h"


def test_it_works_without_a_plugin_data_dir(env):
    _fake_hookrunner(env, env["versions"] / HOOKRUNNER_DIR, "binary")
    env["env"].pop("CLAUDE_PLUGIN_DATA")
    assert _run(env, "h").stdout.strip() == "binary h"
    assert not env["data"].exists()


def test_the_verifier_runs_on_an_old_python_syntax_floor():
    """dist/verify_binary.py and src/binary_integrity.py must parse as Python 3.7."""
    import ast
    for path in (PLUGIN / "dist" / "verify_binary.py", PLUGIN / "src" / "binary_integrity.py"):
        ast.parse(path.read_text(), feature_version=(3, 7))


def test_a_same_size_edit_right_after_the_check_is_still_caught(env):
    """The cache key is nanosecond-precise and includes ctime, so flipping one byte
    (same size) immediately after a verified run, even resetting mtime, is not cached."""
    binary = _fake_hookrunner(env, env["versions"] / HOOKRUNNER_DIR, "binary")
    assert _run(env, "h").stdout.strip() == "binary h"
    stat = binary.stat()
    data = bytearray(binary.read_bytes())
    data[20] ^= 0x01
    binary.write_bytes(bytes(data))
    os.utime(binary, ns=(stat.st_atime_ns, stat.st_mtime_ns))  # put mtime back
    assert binary.stat().st_size == stat.st_size
    assert _run(env, "h").stdout.strip() == "source h"
