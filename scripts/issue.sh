#!/usr/bin/env bash
# Issue (or renew) a certificate for a domain whose DNS lives on PFS/SEUS,
# then optionally install it on Netlify.
#
#   cp .env.example .env && $EDITOR .env
#   ./scripts/issue.sh
#   ./scripts/renew.sh          # same thing, but only renews when < 30 days left
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

: "${PFS_ZONE:?set PFS_ZONE in .env}"
: "${ACME_EMAIL:?set ACME_EMAIL in .env}"
: "${PFS_COOKIE_JAR:?set PFS_COOKIE_JAR in .env}"
: "${PFS_TOTP_SECRET:?set PFS_TOTP_SECRET in .env}"

LEGO="${LEGO:-./lego}"
DATA="${LEGO_DATA:-./data}"
RESOLVERS="${ACME_RESOLVERS:-a.ns.fs5.net:53}"   # the zone's authoritative NS
WAIT="${ACME_PROPAGATION_WAIT:-240s}"
ACTION="${1:-run}"

export EXEC_PATH="$HERE/bin/lego-exec-hook.sh"
export PFS_DNS="$HERE/bin/pfs_dns.py"

if [[ "$ACTION" == "renew" ]]; then
  "$LEGO" renew --days 30 --dns exec --dns.resolvers "$RESOLVERS" \
    --dns.propagation.wait "$WAIT" --path "$DATA" || true
else
  "$LEGO" run --accept-tos --email "$ACME_EMAIL" --dns exec \
    --dns.resolvers "$RESOLVERS" --dns.propagation.wait "$WAIT" \
    --domains "$PFS_ZONE" --path "$DATA"
fi

CRT="$DATA/certificates/$PFS_ZONE.crt"
KEY="$DATA/certificates/$PFS_ZONE.key"
[[ -f "$CRT" && -f "$KEY" ]] || { echo "no certificate produced" >&2; exit 1; }

if [[ -n "${NETLIFY_TOKEN:-}" && -n "${NETLIFY_SITE:-}" ]]; then
  python3 bin/netlify-cert.py "$CRT" "$KEY"
else
  echo "certificate ready: $CRT"
fi
