"""binary_resolver: where install.sh's binaries are, and whether their stored signature holds."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from src import binary_integrity, binary_resolver


@pytest.fixture
def versions(tmp_path, monkeypatch):
    """An empty, private versions dir; never the machine's real one."""
    d = tmp_path / "versions"
    d.mkdir()
    monkeypatch.setenv("CWPILOT_VERSIONS_DIR", str(d))
    return d


@pytest.fixture
def plugin_root(tmp_path, monkeypatch):
    root = tmp_path / "plugin"
    (root / ".claude-plugin").mkdir(parents=True)
    monkeypatch.setattr(binary_resolver, "PLUGIN_ROOT", root)
    monkeypatch.delenv("CWPILOT_AGENT_PROVIDER", raising=False)
    return root


def _manifest(root: Path, directory: str, version: str) -> None:
    (root / directory).mkdir(exist_ok=True)
    (root / directory / "plugin.json").write_text(json.dumps({"version": version}))


def _install(versions: Path, dirname: str, name: str, executable: bool = True) -> Path:
    binary = versions / dirname / name
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\n")
    binary.chmod(0o755 if executable else 0o644)
    return binary


class TestPluginVersion:
    def test_reads_the_claude_manifest(self, plugin_root):
        _manifest(plugin_root, ".claude-plugin", "1.0.0")
        assert binary_resolver.plugin_version() == "1.0.0"

    def test_codex_prefers_its_own_manifest_and_falls_back_to_the_other(self, plugin_root, monkeypatch):
        _manifest(plugin_root, ".claude-plugin", "1.0.0")
        _manifest(plugin_root, ".codex-plugin", "0.1.0")
        monkeypatch.setenv("CWPILOT_AGENT_PROVIDER", "codex")
        assert binary_resolver.plugin_version() == "0.1.0"
        shutil.rmtree(plugin_root / ".codex-plugin")
        assert binary_resolver.plugin_version() == "1.0.0"

    def test_unreadable_is_empty_not_an_error(self, plugin_root):
        assert binary_resolver.plugin_version() == ""


class TestFindCwpilot:
    def test_newest_patch_of_the_plugins_own_minor_wins(self, versions, plugin_root):
        _manifest(plugin_root, ".claude-plugin", "1.2.0")
        _install(versions, "v1.2.3", "cwpilot")
        newest = _install(versions, "v1.2.10", "cwpilot")  # numeric, not lexicographic
        assert binary_resolver.find_cwpilot() == str(newest)

    def test_the_plugins_patch_does_not_affect_which_cwpilot_matches(self, versions, plugin_root):
        """Only major.minor decides compatibility: a plugin 1.2.9 uses a cwpilot v1.2.0."""
        _manifest(plugin_root, ".claude-plugin", "1.2.9")
        installed = _install(versions, "v1.2.0", "cwpilot")
        assert binary_resolver.find_cwpilot() == str(installed)

    def test_another_family_never_wins_even_when_newer(self, versions, plugin_root):
        _manifest(plugin_root, ".claude-plugin", "1.2")
        mine = _install(versions, "v1.2.3", "cwpilot")
        _install(versions, "v2.0.0", "cwpilot")
        _install(versions, "v1.3.9", "cwpilot")
        assert binary_resolver.find_cwpilot() == str(mine)

    def test_unknown_plugin_version_takes_the_newest_of_any_family(self, versions, plugin_root):
        _install(versions, "v1.2.3", "cwpilot")
        newest = _install(versions, "v2.0.0", "cwpilot")
        assert binary_resolver.find_cwpilot() == str(newest)

    def test_a_non_executable_file_is_not_a_binary(self, versions, plugin_root):
        _manifest(plugin_root, ".claude-plugin", "1.2")
        _install(versions, "v1.2.3", "cwpilot", executable=False)
        assert binary_resolver.find_cwpilot() is None

    def test_other_entries_in_the_versions_dir_are_ignored(self, versions, plugin_root):
        _manifest(plugin_root, ".claude-plugin", "1.2")
        _install(versions, "hookrunner-v1.2", "hookrunner")
        (versions / "signing.pub").write_text("key")
        assert binary_resolver.find_cwpilot() is None

    def test_missing_versions_dir_is_none(self, tmp_path, monkeypatch, plugin_root):
        monkeypatch.setenv("CWPILOT_VERSIONS_DIR", str(tmp_path / "absent"))
        assert binary_resolver.find_cwpilot() is None

    def test_path_and_cwpilot_bin_are_never_consulted(self, versions, plugin_root, tmp_path, monkeypatch):
        decoy = tmp_path / "bin" / "cwpilot"
        decoy.parent.mkdir()
        decoy.write_text("#!/bin/sh\n")
        decoy.chmod(0o755)
        monkeypatch.setenv("PATH", str(decoy.parent))
        monkeypatch.setenv("CWPILOT_BIN", str(decoy))
        assert binary_resolver.find_cwpilot() is None


class TestFindHookrunner:
    def test_is_keyed_by_the_plugin_version(self, versions, plugin_root):
        _manifest(plugin_root, ".claude-plugin", "1.2.0")
        _install(versions, "hookrunner-v1.1.0", "hookrunner")
        mine = _install(versions, "hookrunner-v1.2.0", "hookrunner")
        assert binary_resolver.find_hookrunner() == str(mine)

    def test_missing_or_unknown_version_is_none(self, versions, plugin_root):
        assert binary_resolver.find_hookrunner() is None  # no plugin version
        _manifest(plugin_root, ".claude-plugin", "1.2")
        assert binary_resolver.find_hookrunner() is None  # not installed

    def test_path_and_override_are_never_consulted(self, versions, plugin_root, tmp_path, monkeypatch):
        _manifest(plugin_root, ".claude-plugin", "1.2")
        decoy = tmp_path / "bin" / "hookrunner"
        decoy.parent.mkdir()
        decoy.write_text("#!/bin/sh\n")
        decoy.chmod(0o755)
        monkeypatch.setenv("PATH", str(decoy.parent))
        monkeypatch.setenv("HOOKRUNNER_BIN", str(decoy))
        assert binary_resolver.find_hookrunner() is None


needs_openssl = pytest.mark.skipif(shutil.which("openssl") is None, reason="openssl not installed")

SIGN_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "sign-embedded.sh"


def _openssl(*args):
    subprocess.run(["openssl", *args], check=True, capture_output=True)


def _keypair(tmp_path, name):
    priv = tmp_path / f"{name}.pem"
    _openssl("genrsa", "-out", str(priv), "2048")
    pub = subprocess.run(["openssl", "rsa", "-in", str(priv), "-pubout"], check=True,
                         capture_output=True, text=True).stdout
    return priv, pub


def _sign(binary: Path, priv: Path) -> None:
    """Embed a signature with the real release script, exactly as the workflows do."""
    subprocess.run(["bash", str(SIGN_SCRIPT), str(binary), str(priv)], check=True, capture_output=True)


@pytest.fixture
def signed(versions, tmp_path, monkeypatch):
    """A binary signed by the release script, under a throwaway key the resolver is told
    to trust in place of the hardcoded release key."""
    priv, pub = _keypair(tmp_path, "priv")
    monkeypatch.setattr(binary_integrity, "SIGNING_PUBLIC_KEY", pub)
    binary = _install(versions, "v1.2.3", "cwpilot")
    binary.write_bytes(b"#!/bin/sh\n" + bytes(range(256)) * 5000)
    _sign(binary, priv)
    return binary


@needs_openssl
class TestVerifySignature:
    def test_a_genuine_binary_verifies(self, signed):
        assert binary_resolver.verify_signature(signed) is True

    def test_a_large_binary_verifies(self, signed, tmp_path, monkeypatch):
        """Payload spanning several hash chunks."""
        monkeypatch.setattr(binary_integrity, "HASH_CHUNK_BYTES", 1000)
        assert binary_resolver.verify_signature(signed) is True

    def test_a_modified_payload_is_a_positive_mismatch(self, signed):
        data = bytearray(signed.read_bytes())
        data[100] ^= 0xFF
        signed.write_bytes(bytes(data))
        assert binary_resolver.verify_signature(signed) is False

    def test_a_modified_signature_is_a_positive_mismatch(self, signed):
        data = bytearray(signed.read_bytes())
        data[-30] ^= 0xFF
        signed.write_bytes(bytes(data))
        assert binary_resolver.verify_signature(signed) is False

    def test_a_signature_from_another_key_is_a_positive_mismatch(self, versions, tmp_path, signed):
        other, _ = _keypair(tmp_path, "other")
        replaced = _install(versions, "v1.2.4", "cwpilot")
        replaced.write_bytes(b"#!/bin/sh\necho tampered\n")
        _sign(replaced, other)
        assert binary_resolver.verify_signature(replaced) is False

    def test_a_stripped_signature_fails_it_does_not_switch_the_check_off(self, signed):
        """Replacing the binary and dropping the trailer must not pass."""
        signed.write_bytes(b"#!/bin/sh\necho tampered\n")
        assert binary_resolver.verify_signature(signed) is False

    def test_junk_appended_after_the_trailer_fails(self, signed):
        with open(signed, "ab") as binary:
            binary.write(b"junk")
        assert binary_resolver.verify_signature(signed) is False

    def test_a_truncated_binary_fails(self, signed):
        signed.write_bytes(signed.read_bytes()[:-5])
        assert binary_resolver.verify_signature(signed) is False

    def test_an_implausible_length_field_fails(self, signed):
        data = bytearray(signed.read_bytes())
        data[-12:-8] = (0xFFFFFFFF).to_bytes(4, "big")
        signed.write_bytes(bytes(data))
        assert binary_resolver.verify_signature(signed) is False

    def test_the_key_is_not_read_from_the_versions_dir(self, signed, versions, tmp_path):
        """Planting a matching key beside the binary must not make a forged one pass."""
        other, other_pub = _keypair(tmp_path, "other")
        forged = _install(versions, "v1.2.5", "cwpilot")
        forged.write_bytes(b"#!/bin/sh\necho tampered\n")
        _sign(forged, other)
        (versions / "signing.pub").write_text(other_pub)
        (forged.parent / "signing.pub").write_text(other_pub)
        assert binary_resolver.verify_signature(forged) is False

    def test_signature_problem_names_what_is_missing(self, signed):
        assert binary_resolver.signature_problem(signed) is None
        signed.write_bytes(b"#!/bin/sh\n")
        assert "embedded signature" in binary_resolver.signature_problem(signed)

    def test_a_missing_binary_cannot_be_decided(self, versions):
        assert binary_resolver.verify_signature(versions / "v9.9.9" / "cwpilot") is None

    def test_the_hardcoded_key_is_a_valid_rsa_public_key(self):
        _openssl_text = subprocess.run(
            ["openssl", "pkey", "-pubin", "-noout", "-text"], input=binary_integrity.SIGNING_PUBLIC_KEY,
            capture_output=True, text=True)
        assert _openssl_text.returncode == 0 and "Public-Key" in _openssl_text.stdout


def test_missing_openssl_cannot_tell(signed, monkeypatch):
    def no_openssl(*args, **kwargs):
        raise FileNotFoundError("openssl")

    monkeypatch.setattr(binary_integrity.subprocess, "run", no_openssl)
    assert binary_resolver.verify_signature(signed) is None
