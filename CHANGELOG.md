# Changelog

## 0.1.0 — 2026-12-14

First usable release, extracted from a working setup.

- `bin/pfs_dns.py`: zone lookup from the domains API, TOTP step-up
  (`POST /api/dns/2fa/verify`), TXT add / delete / list.
- `bin/lego-exec-hook.sh`: hook for lego's `exec` DNS provider; positional
  arguments (`present|cleanup`, fqdn with trailing dot, value).
- `bin/netlify-cert.py`: install an externally issued certificate as a Netlify
  custom certificate.
- `scripts/issue.sh`, `scripts/renew.sh`: end-to-end issue/renew with optional
  upload, config through `.env`.
- Fixes found while using it for real:
  - send a browser `User-Agent`, otherwise Cloudflare answers 1010 to the
    platform API;
  - parse `#HttpOnly_` prefixed lines from a Netscape cookie jar, otherwise the
    session cookie is silently skipped and every call returns 401;
  - fixed propagation wait (240s) instead of active checks, because a
    panel-backed zone syncs to its authoritative servers with a lag.
