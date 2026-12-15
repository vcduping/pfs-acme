#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pfs_dns.py — manage TXT records on a PFS/SEUS-hosted DNS zone.

Written for one specific situation: a domain whose DNS is hosted on the
PFS platform (SEUS Community), which exposes a JSON API behind two gates:

  1. the account needs TOTP ("two-factor") enabled at all, and
  2. every DNS write needs a recent step-up: POST /api/dns/2fa/verify
     with a fresh code, which returns a short-lived cookie.

Both are fine for a human clicking around in a browser and painful for a
cron job. This script does the dance so a certificate hook can call:

    pfs_dns.py add   --zone example.is-a.si --name _acme-challenge --value abc
    pfs_dns.py del   --zone example.is-a.si --name _acme-challenge --value abc
    pfs_dns.py list  --zone example.is-a.si

Environment:
    PFS_API          default https://s.eus
    PFS_COOKIE_JAR   path to a Netscape cookie jar exported from the browser
                     (or produced by a login helper). Required.
    PFS_TOTP_SECRET  base32 TOTP secret of the account. Required for writes.
    PFS_PROXY        optional proxy URL, e.g. socks5h://127.0.0.1:1080
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import MozillaCookieJar


def _env(name: str, default: str | None = None) -> str:
    val = os.environ.get(name, default)
    if not val:
        sys.exit(f"missing environment variable {name}")
    return val


_JAR_CACHE: dict[str, "MozillaCookieJar"] = {}


def _jar(jar_path: str) -> "MozillaCookieJar":
    """Cookie jar shared by every request, so the step-up cookie is kept."""
    if jar_path not in _JAR_CACHE:
        cj = MozillaCookieJar(jar_path)
        cj.load(ignore_discard=True, ignore_expires=True)
        _JAR_CACHE[jar_path] = cj
    return _JAR_CACHE[jar_path]


def _opener(jar_path: str) -> urllib.request.OpenerDirector:
    handlers = [urllib.request.HTTPCookieProcessor(_jar(jar_path))]
    proxy = os.environ.get("PFS_PROXY")
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener(*handlers)


def _cookie_header(jar_path: str) -> str:
    pairs = []
    with open(jar_path, "r", encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            if not line.strip():
                continue
            if line.startswith("#HttpOnly_"):
                line = line[len("#HttpOnly_"):]
            elif line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 7:
                pairs.append(f"{parts[5]}={parts[6]}")
    if not pairs:
        sys.exit(f"no cookies found in {jar_path}")
    return "; ".join(pairs)


def _request(method: str, path: str, jar: str, body: dict | None = None) -> tuple[int, str]:
    url = _env("PFS_API", "https://s.eus").rstrip("/") + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    # the platform sits behind Cloudflare and rejects the default urllib agent
    req.add_header(
        "User-Agent",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    )
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    try:
        with _opener(jar).open(req, timeout=30) as resp:
            out = resp.read().decode("utf-8", "replace")
            _jar(jar).save(ignore_discard=True, ignore_expires=True)
            return resp.status, out
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


def totp(secret: str, step: int = 30, digits: int = 6, now: float | None = None) -> str:
    now = now or time.time()
    key = base64.b32decode(secret.upper() + "=" * ((8 - len(secret) % 8) % 8))
    counter = int(now // step)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


def step_up(jar: str) -> None:
    """Refresh the DNS 2FA window (the platform grants ~2 hours per check)."""
    secret = _env("PFS_TOTP_SECRET")
    status, body = _request("POST", "/api/dns/2fa/verify", jar, {"code": totp(secret)})
    if status != 200:
        sys.exit(f"step-up failed ({status}): {body[:200]}")


def zone_id(zone: str, jar: str) -> str:
    """Resolve a domain name to the DNS zone id via the domains API."""
    status, body = _request("GET", "/api/domains", jar)
    if status != 200:
        sys.exit(f"cannot list domains ({status}): {body[:200]}")
    for item in json.loads(body).get("items", []):
        if item.get("fqdn", "").lower() == zone.lower():
            status, zbody = _request("GET", f"/api/dns/zones?domainId={item['id']}", jar)
            if status != 200:
                sys.exit(f"cannot list zones ({status}): {zbody[:200]}")
            zones = json.loads(zbody).get("items", [])
            if not zones:
                sys.exit(f"no DNS zone for {zone}")
            return zones[0]["id"]
    sys.exit(f"domain {zone} not found in this account")


def records(zone: str, jar: str) -> list[dict]:
    zid = zone_id(zone, jar)
    status, body = _request("GET", f"/api/dns/zones/{zid}", jar)
    if status != 200:
        sys.exit(f"cannot read zone ({status}): {body[:200]}")
    data = json.loads(body)
    return data.get("records") or data.get("items") or []


def cmd_add(args: argparse.Namespace) -> int:
    step_up(args.jar)
    zid = zone_id(args.zone, args.jar)
    rel = args.name
    if rel.endswith("." + args.zone):
        rel = rel[: -(len(args.zone) + 1)]
    rel = rel.rstrip(".")
    payload = {"type": "TXT", "name": rel, "content": args.value, "ttl": args.ttl}
    status, body = _request("POST", f"/api/dns/zones/{zid}/records", args.jar, payload)
    if status not in (200, 201):
        sys.exit(f"add failed ({status}): {body[:200]}")
    print(f"added TXT {rel}.{args.zone} ttl={args.ttl}")
    return 0


def cmd_del(args: argparse.Namespace) -> int:
    step_up(args.jar)
    zid = zone_id(args.zone, args.jar)
    rel = args.name
    if rel.endswith("." + args.zone):
        rel = rel[: -(len(args.zone) + 1)]
    rel = rel.rstrip(".")
    removed = 0
    for rec in records(args.zone, args.jar):
        if rec.get("type") != "TXT":
            continue
        if rec.get("name", "").rstrip(".") != rel:
            continue
        if args.value and rec.get("content") != args.value:
            continue
        status, body = _request("DELETE", f"/api/dns/zones/{zid}/records/{rec['id']}", args.jar)
        if status not in (200, 204):
            print(f"delete {rec['id']} failed ({status}): {body[:120]}", file=sys.stderr)
        else:
            removed += 1
    print(f"removed {removed} record(s)")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    for rec in records(args.zone, args.jar):
        if args.type and rec.get("type") != args.type:
            continue
        print(f"{rec.get('type'):6} {rec.get('name'):30} {rec.get('content')}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--jar", default=os.environ.get("PFS_COOKIE_JAR"), help="cookie jar path")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="create a TXT record")
    p_add.add_argument("--zone", required=True)
    p_add.add_argument("--name", required=True)
    p_add.add_argument("--value", required=True)
    p_add.add_argument("--ttl", type=int, default=60)
    p_add.set_defaults(func=cmd_add)

    p_del = sub.add_parser("del", help="delete TXT record(s) matching name/value")
    p_del.add_argument("--zone", required=True)
    p_del.add_argument("--name", required=True)
    p_del.add_argument("--value", default=None)
    p_del.set_defaults(func=cmd_del)

    p_list = sub.add_parser("list", help="list records in the zone")
    p_list.add_argument("--zone", required=True)
    p_list.add_argument("--type", default=None)
    p_list.set_defaults(func=cmd_list)

    args = parser.parse_args()
    if not args.jar:
        sys.exit("pass --jar or set PFS_COOKIE_JAR")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
