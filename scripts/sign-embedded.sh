#!/usr/bin/env bash
# Sign a binary and append the signature to it as a trailer, in place.
#
#   sign-embedded.sh <cwpilot> <private-key.pem> [passin-spec]
#
# passin-spec is an openssl -passin argument (e.g. env:SIGNING_KEY_PASSWORD); omit it for
# an unencrypted key. Layout and verifier: plugin/src/binary_integrity.py. Run this as the
# LAST step of the build -- any later strip/UPX/rewrite invalidates the signature.
set -euo pipefail

bin=${1:?usage: $0 <cwpilot> <private-key.pem> [passin-spec]}
key=${2:?usage: $0 <cwpilot> <private-key.pem> [passin-spec]}
passin=${3:-}

MAGIC=CWPSIG01

[ -f "$bin" ] || { echo "no such binary: $bin" >&2; exit 2; }
[ -r "$key" ] || { echo "no such key: $key" >&2; exit 2; }

# Signing an already-signed file would bury the first trailer inside the payload.
if tail -c 8 "$bin" | cmp -s - <(printf %s "$MAGIC"); then
  echo "$bin already carries an embedded signature; sign the unsigned build" >&2
  exit 1
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

args=(dgst -sha256 -sign "$key" -out "$tmp/sig.bin")
[ -z "$passin" ] || args+=(-passin "$passin")
openssl "${args[@]}" "$bin"

siglen=$(stat -c %s "$tmp/sig.bin" 2>/dev/null || stat -f %z "$tmp/sig.bin")
printf "$(printf '\\%03o\\%03o\\%03o\\%03o' \
  $((siglen >> 24 & 255)) $((siglen >> 16 & 255)) $((siglen >> 8 & 255)) $((siglen & 255)))" > "$tmp/len.bin"

cat "$tmp/sig.bin" "$tmp/len.bin" >> "$bin"
printf '%s' "$MAGIC" >> "$bin"
echo "signed $bin (+$((siglen + 4 + ${#MAGIC})) bytes)"
