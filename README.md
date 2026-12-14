# pfs-acme

Get a Let's Encrypt certificate for a domain whose DNS zone is hosted on a
PFS/SEUS-style platform, and (optionally) install it on a host whose own ACME
flow refuses to cooperate.

```
lego ──DNS-01──► exec hook ──► pfs_dns.py ──► PFS JSON API
                                   │
                            TOTP step-up + TXT add/remove
```

## The problem

Some free-domain platforms host the zone for you: you do not get nameservers,
you get a DNS panel with a JSON API behind it. That is fine for a browser and
awkward for everything else:

* **Every DNS write needs a two-factor step-up.** The account must have TOTP
  enabled at all, and each write requires a recent code: the platform returns a
  short-lived cookie (about two hours) after `POST /api/dns/2fa/verify`.
* **The zone id is not the domain name.** You have to walk the domains API to
  find the domain, then its zone, before you can touch a record.
* **There is no provider plugin** for this platform in acme.sh, lego or
  certbot, so DNS-01 looks impossible until you write the hook yourself.

The usual workaround — hoping the web host issues the certificate — is not a
workaround. A host can sit in "waiting on DNS" for hours because its first
validation attempt happened while the site was private, and then retry on its
own schedule, which is to say: never.

## What this repository does

1. `bin/pfs_dns.py` — small CLI that resolves the zone, performs the TOTP
   step-up, and adds/removes TXT records through the platform API.
2. `bin/lego-exec-hook.sh` — the hook lego's `exec` DNS provider expects.
   lego passes `present|cleanup`, the fqdn with a trailing dot, and the value
   as positional arguments.
3. `bin/netlify-cert.py` — installs the resulting certificate on a Netlify
   site as a *custom certificate*, which is what you need when Netlify's own
   issuance is stuck.
4. `scripts/issue.sh` / `scripts/renew.sh` — the whole flow, config-driven.

## Requirements

* `lego` v5 (single static binary) — <https://github.com/go-acme/lego/releases>
* Python 3.9+, `bash`
* A signed-in cookie jar for the platform (export from your browser)
* The account's TOTP secret (you enabled 2FA to use the DNS panel; the secret
  is the same one your authenticator app has)

## Quick start

```bash
cp .env.example .env
$EDITOR .env                      # PFS_ZONE, cookie jar, TOTP secret, email

./scripts/issue.sh                # lego run + optional Netlify upload
./scripts/renew.sh                # renew when < 30 days left, then re-upload
```

Cron, twice a month:

```cron
17 4 14 */2 *  /srv/pfs-acme/scripts/renew.sh >> /srv/pfs-acme/renew.log 2>&1
```

## Configuration

| Variable | Purpose |
|---|---|
| `PFS_ZONE` | the domain, e.g. `example.is-a.si` |
| `ACME_EMAIL` | contact for the ACME account |
| `PFS_COOKIE_JAR` | Netscape-format cookies of a signed-in session |
| `PFS_TOTP_SECRET` | base32 secret used for the DNS step-up |
| `PFS_API` | platform base URL (default `https://s.eus`) |
| `PFS_PROXY` | proxy for the API, when the platform is geo-restricted |
| `ACME_RESOLVERS` | resolver used for propagation checks; point it at the zone's authoritative NS to skip cache lag |
| `ACME_PROPAGATION_WAIT` | fixed wait instead of active propagation checks (240s is a safe value for a panel-backed zone) |
| `NETLIFY_TOKEN`, `NETLIFY_SITE` | optional, to install the certificate on Netlify |

## Using the pieces separately

```bash
# inspect / edit records by hand
export PFS_COOKIE_JAR=~/cookies.txt PFS_TOTP_SECRET=... PFS_PROXY=socks5h://127.0.0.1:1080
bin/pfs_dns.py list --zone example.is-a.si --type TXT
bin/pfs_dns.py add  --zone example.is-a.si --name _acme-challenge --value hello
bin/pfs_dns.py del  --zone example.is-a.si --name _acme-challenge

# install an existing certificate on Netlify
NETLIFY_TOKEN=... NETLIFY_SITE=... bin/netlify-cert.py fullchain.pem privkey.pem
```

Any other ACME client with a scriptable DNS hook can use `pfs_dns.py` too —
certbot's `--manual-auth-hook` and acme.sh's `--dns` shell mode both work if
you wrap it in a two-line shim.

## Limits worth knowing before you start

* **Only TXT records are managed here.** That is all DNS-01 needs; A/AAAA are
  left to the panel (or to your host's instructions).
* **The cookie expires.** When the session dies the script fails loudly at the
  step-up or the domain lookup; refresh the jar. Do not put a long-lived
  session in a repository.
* **The propagation wait is real.** A panel-backed zone can take one to two
  minutes to reach its authoritative servers, which is why the default is a
  fixed 240 seconds instead of an active check that would fail on a stale
  cache.
* **This is not a general-purpose DNS client.** It speaks one platform's JSON
  API because that platform has no ACME plugin. If your provider has an
  official lego/acme.sh integration, use that instead.
* **A Netlify custom certificate is not auto-renewed by Netlify.** Once you
  upload one, replacing it before `notAfter` is your job — hence
  `scripts/renew.sh` and the cron line above.

## Background

Written while recovering HTTPS for a domain on exactly such a platform: the
host's ACME flow had been "waiting on DNS" for over an hour, the DNS check
eventually passed, and the certificate still never arrived. Issuing it through
DNS-01 and uploading it took eleven minutes. The hook and the uploader are
published because the next person will hit the same wall.

## License

MIT — see [LICENSE](LICENSE).

## Project site

The documentation site in `site/` is published at <https://pfs-acme.is-a.si>
(Netlify, custom certificate issued with this very repository — see
`scripts/issue.sh`).
