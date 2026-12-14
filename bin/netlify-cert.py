#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""netlify-cert.py — install a certificate issued elsewhere on a Netlify site.

Netlify normally issues and renews Let's Encrypt certificates itself. When its
ACME queue does not produce one (DNS check stuck, site was private during the
first validation attempt, ...), a site can still be served over TLS by
uploading a certificate obtained through another path — for example the
DNS-01 flow in this repository.

Usage:
    NETLIFY_TOKEN=... NETLIFY_SITE=... ./netlify-cert.py fullchain.pem privkey.pem

The certificate is accepted as a "custom certificate": Netlify serves it for
the site's domains and stops renewing it, so the caller is responsible for
replacing it before `notAfter`.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request


def main() -> int:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    cert_path, key_path = sys.argv[1], sys.argv[2]
    token = os.environ.get("NETLIFY_TOKEN") or sys.exit("set NETLIFY_TOKEN")
    site = os.environ.get("NETLIFY_SITE") or sys.exit("set NETLIFY_SITE")
    api = os.environ.get("NETLIFY_API", "https://api.netlify.com/api/v1")
    proxy = os.environ.get("NETLIFY_PROXY")

    payload = json.dumps(
        {
            "certificate": open(cert_path, encoding="utf-8").read(),
            "key": open(key_path, encoding="utf-8").read(),
        }
    ).encode()

    req = urllib.request.Request(f"{api.rstrip('/')}/sites/{site}/ssl", data=payload, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")

    opener = urllib.request.build_opener()
    if proxy:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        )

    try:
        with opener.open(req, timeout=60) as resp:
            body = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        sys.exit(f"upload failed ({exc.code}): {exc.read().decode('utf-8', 'replace')[:300]}")

    print(json.dumps({k: body.get(k) for k in ("id", "state", "domains", "expires_at")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
