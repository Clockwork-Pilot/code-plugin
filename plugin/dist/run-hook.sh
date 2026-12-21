#!/bin/bash
# The plugin's only hook entrypoint. Every entry in hooks/hooks.json calls:
#
#   ${CLAUDE_PLUGIN_ROOT}/dist/run-hook.sh <handler_name>
#
# The hookrunner is the binary install.sh puts at
#   <versions_dir>/hookrunner-v<plugin version>/hookrunner
# (versions_dir: $CWPILOT_VERSIONS_DIR, default ~/.local/share/cwpilot-versions). That is
# the only place it is looked for: $HOOKRUNNER_BIN and $PATH are never consulted, because
# it runs on every hook with nobody typing a command, so an environment able to name it
# would be arbitrary code in the process that sees every prompt and tool call.
# A hook never downloads anything. SessionStart tells the user how to install it; until
# then, and whenever it is absent, the same handlers run from source below.
set -eu

handler="${1:?run-hook.sh: missing handler name}"
shift

# $CLAUDE_PLUGIN_ROOT is what the harness guarantees to every hook subprocess. The
# Codex hook host uses PLUGIN_ROOT instead, so accept it only as a fallback. No
# fallback to ../ from $0: a wrong root would run the wrong checkout's handlers,
# which is worse than not running at all.
plugin_root="${CLAUDE_PLUGIN_ROOT:-${PLUGIN_ROOT:-}}"
if [ -z "${plugin_root}" ]; then
  echo "run-hook.sh: CLAUDE_PLUGIN_ROOT or PLUGIN_ROOT is unset" >&2
  exit 1
fi

# This plugin's version, from the manifest of the host it runs under (Codex ships
# .codex-plugin/plugin.json, Claude Code .claude-plugin/plugin.json; the other is only a
# fallback). The hookrunner is released under the same version as the plugin.
if [ "${CWPILOT_AGENT_PROVIDER:-}" = "codex" ]; then
  manifests=".codex-plugin/plugin.json .claude-plugin/plugin.json"
else
  manifests=".claude-plugin/plugin.json .codex-plugin/plugin.json"
fi
version=""
for manifest in ${manifests}; do
  version="$(sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' \
    "${plugin_root}/${manifest}" 2>/dev/null | head -1)"
  [ -n "${version}" ] && break
done

binary=""
if [ -n "${version}" ]; then
  binary="${CWPILOT_VERSIONS_DIR:-${HOME:-}/.local/share/cwpilot-versions}/hookrunner-v${version}/hookrunner"
fi
# The hookrunner sees every prompt and tool call, so it is only run once its embedded
# signature has verified against the key hardcoded in the plugin. A hookrunner that fails
# is NOT run: the same handlers run from source below, and SessionStart tells the user.
#
# Hooks fire on every tool call, so a good result is remembered per (path, inode, size,
# mtime) in the plugin data dir -- a hit costs one stat. Only a miss starts python, through
# dist/verify_binary.py, which is stdlib-only and needs just python3 3.7+ (the plugin's own
# source needs 3.10, which macOS's system python3 is not). Exit 0 verified, 1 failed,
# 2 could not be decided (no python3 or openssl): that runs it, the same fail-soft rule as
# cwpilot.
hookrunner_trusted() {
  data_dir="${CLAUDE_PLUGIN_DATA:-${PLUGIN_DATA:-}}"
  # inode, size, mtime and ctime to the nanosecond (GNU stat, then BSD/macOS): whole
  # seconds would miss a same-size edit made right after the check, and ctime, unlike
  # mtime, cannot be set back by the editor.
  stamp="$(stat -c '%i:%s:%.9Y:%.9Z' "$1" 2>/dev/null || stat -f '%i:%z:%Fm:%Fc' "$1" 2>/dev/null || true)"
  cache="${data_dir:+${data_dir}/hookrunner-verified}"
  if [ -n "${cache}" ] && [ -n "${stamp}" ] && [ -f "${cache}" ] \
      && [ "$(cat "${cache}" 2>/dev/null)" = "$1:${stamp}" ]; then
    return 0
  fi
  verdict=0
  "${CWPILOT_PYTHON:-python3}" "${plugin_root}/dist/verify_binary.py" "$1" \
    </dev/null >/dev/null 2>&1 || verdict=$?
  case "${verdict}" in
    0)
      if [ -n "${cache}" ] && [ -n "${stamp}" ]; then
        mkdir -p "${data_dir}" 2>/dev/null && printf '%s' "$1:${stamp}" > "${cache}" 2>/dev/null || true
      fi
      return 0 ;;
    1) return 1 ;;
    *) return 0 ;;
  esac
}

if [ -n "${binary}" ] && [ -x "${binary}" ] && hookrunner_trusted "${binary}"; then
  exec "${binary}" "$handler" "$@"
fi

# Source fallback: no binary anywhere, so run the same handlers from the checkout.
cd "$plugin_root"
hook_python="${CWPILOT_PYTHON:-python3}"
# No hookrunner and no python: nothing can run the handlers, so say how to get the
# hookrunner (which needs no python) instead of dying on "exec: python3: not found".
if ! command -v "$hook_python" >/dev/null 2>&1; then
  {
    echo "cwpilot: no python found. Install the hookrunner and cwpilot binaries yourself, or ask your agent:"
    echo
    echo "  curl -fsSL install.clockwork-pilot.com | sh -s -- ${version}"
  } >&2
  exit 1
fi
exec "$hook_python" -m hooks "$handler" "$@"
