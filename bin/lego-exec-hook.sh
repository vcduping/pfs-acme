#!/usr/bin/env bash
# lego exec-provider hook for DNS-01 on a PFS/SEUS-hosted zone.
#
# lego calls this as:  <hook> present|cleanup  <fqdn-with-trailing-dot>  <txt-value>
# Requires: python3, pfs_dns.py on PATH (or PFS_DNS pointing at it)
set -euo pipefail

MODE="${1:?mode}"
FQDN="${2:?fqdn}"
VALUE="${3:?value}"
ZONE="${PFS_ZONE:?set PFS_ZONE, e.g. example.is-a.si}"

PFS_DNS="${PFS_DNS:-$(dirname "$0")/pfs_dns.py}"
FQDN="${FQDN%.}"

name="${FQDN%.$ZONE}"

case "$MODE" in
  present)
    python3 "$PFS_DNS" add --zone "$ZONE" --name "$name" --value "$VALUE"
    ;;
  cleanup)
    python3 "$PFS_DNS" del --zone "$ZONE" --name "$name" --value "$VALUE"
    ;;
  *)
    echo "unknown mode: $MODE" >&2
    exit 1
    ;;
esac
