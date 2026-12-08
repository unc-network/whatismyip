# What Is My IP?

A Flask web application that tells users their IP address and provides detailed network diagnostics — especially useful for campus networks where users need to know whether they appear on-campus, what VLAN they're on, or whether a VPN is active.

Built and operated by [UNC Information Technology Services](https://its.unc.edu/). Designed to be adapted for other higher-education institutions.

> **Note:** This GitHub repository is a read-only mirror. The canonical repository is hosted on UNC's internal GitLab instance, which is not reachable from the public internet. Please open issues here on GitHub and we will review them.

![What Is My IP screenshot](docs/whatismyip.jpeg)

---

## What it does

**For all visitors:**

- IPv4 and IPv6 address detection (via separate dual-stack endpoints)
- ISP name and geolocation
- Internet DNS provider identification — shows which DNS resolver your device is actually using (similar to a DNS leak test; useful for verifying VPN DNS routing)
- DNS security filtering status (tests whether your DNS provider blocks malicious domains)

**For campus devices (addresses matching configured CIDR blocks):**

- VLAN name and ID
- DHCP server, router, and lease details from Infoblox IPAM
- NAC endpoint details from Extreme Networks XMC (switch port, policy, connection type)
- Building name and map location for wired and wireless connections (via building lookup API)
- Cisco Meraki wireless enrichment — AP name, SSID, VLAN, manufacturer, signal quality (RSSI/SNR) when connected to a Meraki AP

**Metrics dashboard** (`/metrics`): aggregate usage statistics — IP version breakdown, campus vs. off-campus ratio, ISP distribution, country distribution, and daily visit trends.

---

## Architecture

```text
Browser
  │
  ├── GET /          → home page (Flask/Jinja2 template)
  └── GET /hostinfo  → JSON API (IP details, geolocation, IPAM, NAC)
           │
           ├── ip-api.com / iplocation.net   — geolocation (public API)
           ├── Infoblox IPAM                 — network/VLAN/DHCP details (campus only)
           ├── Extreme Networks XMC          — NAC endpoint details (campus only)
           ├── Cisco Meraki Dashboard API    — AP details and signal quality (campus wireless only)
           └── Building API (NIT)            — building name & location (wired switch or wireless AP)
```

The front-end fetches `/hostinfo` twice — once over IPv4 and once over IPv6 — to determine which address family is active. All JS/CSS dependencies (Bootstrap/MDB, Font Awesome, jQuery) are served locally with no external CDN calls at runtime.

---

## Detection flow

Each request passes through up to four enrichment stages: client IP from HTTP → Infoblox IPAM → NAC / Extreme XMC → building lookup via NIT. A full description of each stage, the fallback logic between them, and a field-by-field source table is in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

---

## Prerequisites

- Python 3.12 recommended; Python 3.11 is the minimum required by the application. The dependency locks are generated and tested on Python 3.12, and CI/Docker target 3.12.16.
- pip / virtualenv

### DNS configuration for dual-stack detection

The dual-stack IPv4/IPv6 detection relies on separate hostnames with deliberately restricted DNS records. The browser's Happy Eyeballs algorithm will choose IPv6 when both record types are present, so the per-protocol hostnames must advertise only one record type each:

| Hostname                       | DNS records required  | Purpose                                           |
| ------------------------------ | --------------------- | ------------------------------------------------- |
| `whatismyip.example.edu`       | A **and** AAAA        | Primary site URL — reachable over both protocols  |
| `ipv4.whatismyip.example.edu`  | A only (no AAAA)      | Forces IPv4 — browsers cannot fall back to IPv6   |
| `ipv6.whatismyip.example.edu`  | AAAA only (no A)      | Forces IPv6 — browsers cannot fall back to IPv4   |

Set these three hostnames in `FLASK_SERVER_URL`, `FLASK_IPV4_SERVER_URL`, and `FLASK_IPV6_SERVER_URL` respectively. If your institution does not have IPv6 on campus, leave `FLASK_IPV6_SERVER_URL` empty and the dual-stack check is skipped automatically.

**Optional external integrations** (the app runs without them; campus-specific sections are simply omitted):

| Integration             | Purpose                                             | Required?  |
| ----------------------- | --------------------------------------------------- | ---------- |
| Infoblox IPAM           | Network, VLAN, and DHCP details for campus IPs      | Optional   |
| Extreme Networks XMC    | NAC endpoint details (switch port, policy)          | Optional   |
| Cisco Meraki Dashboard  | AP details and signal quality for Meraki wireless   | Optional   |
| Building API (NIT)      | Building name and map (wired switch or wireless AP) | Optional   |
| Google Maps API         | Embedded map (when `[map] provider = "google"`)     | Optional   |
| Speedtest Custom        | Branded speed test iframe                           | Optional   |

---

## Quick start (local development)

```bash
git clone <repo-url>
cd whatismyip

python -m venv env
source env/bin/activate          # Windows: env\Scripts\activate
python -m pip install --require-hashes -r requirements.txt

cp .env.example .env             # edit .env with your values
cp data/config.toml.example data/config.toml   # edit with your campus CIDR blocks

flask --app whatismyip run
```

Open <http://127.0.0.1:5000>.

### Debugging a specific IP address locally

Set `CLIENT_ADDRESS` in your `.env` (no `FLASK_` prefix) to override the detected address for every request. This is useful for testing campus-specific lookups without being on the campus network:

```bash
CLIENT_ADDRESS=152.2.1.2   # treated as the visitor's IP for all routes
```

Remove or unset the variable to go back to real address detection.

### Simulate mode

Simulate mode renders a fully synthetic campus visitor without requiring any campus integrations (Infoblox, XMC, Meraki) or a campus IP address. It is useful for development, UI walkthroughs, and demonstrating the tool to other institutions.

Two modes are available:

|Mode|URL|
|---|---|
|On-campus (dual-stack wireless)|`?simulate=oncampus`|
|Off-campus (dual-stack ISP)|`?simulate=offcampus`|

```text
http://localhost:5000/?simulate=oncampus
http://localhost:5000/?simulate=offcampus
```

**`oncampus`** shows a complete dual-stack campus wireless visitor: IPAM data, NAC/XMC details, a Meraki wireless card (SSID, signal, AP info), building location map, and DNS security active — all populated with RFC 5737 documentation addresses and clearly synthetic identifiers.

**`offcampus`** shows a dual-stack off-campus visitor on a residential ISP (Charter Communications, Durham NC), with the campus VPN suggestion card visible in the More Details section and DNS security shown as inactive.

No external API calls are made in either simulate mode — DNS, EDNS, and security filtering rows are all injected client-side with static values. Simulate mode also skips metrics recording, so it is safe to use in production for demos without polluting usage data.

---

## Configuration

Configuration lives in two places:

### Environment variables (`.env` / OpenShift secrets)

Copy `.env.example` to `.env` and fill in values. See that file for descriptions of every variable.

Key variables:

| Variable                                             | Description                                         |
| ---------------------------------------------------- | --------------------------------------------------- |
| `FLASK_SECRET_KEY`                                   | Random secret for Flask sessions                    |
| `FLASK_SERVER_URL`                                   | Primary public URL                                  |
| `FLASK_IPV4_SERVER_URL`                              | IPv4-only hostname for dual-stack detection         |
| `FLASK_IPV6_SERVER_URL`                              | IPv6-only hostname for dual-stack detection         |
| `FLASK_IB_SERVER`                                    | Infoblox IPAM hostname                              |
| `FLASK_IB_USERNAME` / `FLASK_IB_PASSWORD`            | Infoblox API credentials                            |
| `FLASK_XMC_SERVER`                                   | Extreme Networks XMC hostname                       |
| `FLASK_XMC_CLIENT_ID` / `FLASK_XMC_SECRET`           | XMC OAuth credentials                               |
| `FLASK_NIT_SERVER` / `FLASK_NIT_AUTH`                | Building API hostname and auth token                |
| `FLASK_MERAKI_API_KEY`                               | Meraki Dashboard API key (read-only recommended)    |
| `FLASK_MERAKI_ORG_ID`                                | Meraki organization ID                              |
| `FLASK_GOOGLE_MAPS_API_KEY`                          | Google Maps embed API key                           |
| `FLASK_METRICS_USERNAME` / `FLASK_METRICS_PASSWORD`  | Basic auth for `/metrics` (leave blank for public)  |

Flask picks up all `FLASK_`-prefixed variables automatically via `app.config.from_prefixed_env()`.

### `data/config.toml`

Runtime configuration that can be changed without redeploying code. On OpenShift this file lives on a PersistentVolumeClaim. The app writes a default copy from `data/config.toml.example` on first start if the file is missing.

```toml
[site]
name = "Your Institution Name"
city = "Your City"
country_code = "US"
country_name = "United States"
lat = 0.0
lon = 0.0

[dns]
# URL blocked by your DNS security filtering service (leave empty to disable the test)
security_filter_test_url = ""

# Optional /dns-lookup comparison page
lookup_enabled = true
page_campus_only = false
internal_results_campus_only = true
internal_resolver = "192.0.2.53"
public_resolver = "8.8.8.8"

[map]
# "leaflet" uses OpenStreetMap tiles — free, no API key required (default)
# "google"  uses the Google Maps JavaScript API — requires FLASK_GOOGLE_MAPS_API_KEY
provider = "leaflet"

[campus]
# CIDR blocks treated as campus addresses
networks = [
    "192.0.2.0/24",
    "10.0.0.0/8",
    "2001:db8::/32",
]
```

The `[site]` block provides the ISP name and geolocation used when a visitor's IP is a private or campus address that the public geolocation API cannot resolve.

Networks are parsed into `ipaddress.ip_network` objects at startup — changes require a restart.

The optional DNS lookup page sends queries from the application server directly
to the configured internal and public resolvers. By default the page can be
opened by anyone, but internal split-horizon answers are returned only to
clients whose address matches `[campus].networks`. Set `page_campus_only = true`
to restrict the whole page. Resolver addresses are configuration-only and
cannot be supplied by visitors.

The application rejects request bodies larger than 16 KiB, applies both
per-client and process-wide query limits, and permits at most four DNS lookups
to execute concurrently per process. DNS answer output is capped at 100 records
and 64 KiB of record data; the page reports when an answer was truncated.

### Optional tuning settings

The example config contains deployment choices. Omitted tuning settings use the
built-in defaults below; add overrides to the named TOML section only when needed.
Restart the application after configuration changes. Rate and concurrency limits
apply per process; deployments with multiple workers can also limit traffic at ingress.

| Section | Setting | Default |
| --- | --- | --- |
| `dns` | `query_timeout_seconds` | `3.0` |
| `dns` | `queries_per_minute` | `30` |
| `dns` | `global_queries_per_minute` | `300` |
| `dns` | `max_concurrent_lookups` | `4` |
| `dns` | `allowed_record_types` | `A`, `AAAA`, `CNAME`, `MX`, `TXT`, `NS`, `SOA`, `PTR` |
| `hostinfo` | `rate_limit_enabled` | `true` |
| `hostinfo` | `requests_per_minute` | `6` |
| `hostinfo` | `burst` | `8` |
| `hostinfo` | `global_requests_per_minute` | `120` |
| `geolocation` | `cache_ttl_seconds` | `3600` |
| `geolocation` | `failure_cache_ttl_seconds` | `60` |
| `geolocation` | `connect_timeout_seconds` | `1.0` |
| `geolocation` | `read_timeout_seconds` | `2.0` |
| `geolocation` | `circuit_breaker_failures` | `3` |
| `geolocation` | `circuit_breaker_window_seconds` | `30` |
| `geolocation` | `circuit_breaker_cooldown_seconds` | `60` |
| `geolocation` | `circuit_breaker_max_cooldown_seconds` | `300` |

Hostinfo limits allow brief page-load bursts, then replenish at the configured
rate. Geolocation caches successful and failed responses separately; consecutive
failures suspend upstream calls, with recovery backoff bounded by the maximum cooldown.

For certificate-check configuration, trust bundles, and tuning defaults, see
[TLS certificate diagnostics](docs/TLS-DIAGNOSTICS.md).

`metrics.window_days` controls the dashboard window; `metrics.retention_days`
controls pruning of raw events and daily totals. Keep retention at least as long
as the dashboard window. The defaults are 30 and 90 days. Storage requirements
depend on traffic volume and retention.

### DNS security filtering test

The `[dns] security_filter_test_url` setting enables the **Campus DNS Security** row in the connectivity card. Leave it empty to hide the row entirely.

**How it works:** The visitor's browser (not the server) performs a `fetch()` to the configured URL using `HEAD` and `no-cors` mode. Because the test runs client-side, it uses the visitor's actual DNS resolver — not the server's.

- If filtering is **active**: the DNS security service blocks the domain (either fails to resolve it or redirects to a block page the browser treats as a network error). The fetch throws a `TypeError` → displayed as **Active**.
- If filtering is **inactive**: the fetch reaches the server and returns without a network-level error, even if the response is CORS-rejected. → displayed as **Inactive**.
- A 5-second timeout or any other error → **Unable to verify**.

**Choosing a test URL:** Use a URL your DNS filtering vendor provides specifically for this purpose — a domain that is permanently listed as blocked by their service but is otherwise harmless. Most enterprise DNS filtering vendors (Akamai ETP, Cisco Umbrella, Zscaler, etc.) publish an official phishing or malware test URL for exactly this use. Do not use a real malicious domain; use the vendor's sanctioned test endpoint so the result is reliable and the domain stays consistently blocked.

The test URL **must use `https://`**. Browsers block mixed-content requests — JavaScript on an HTTPS page cannot make outbound HTTP fetch calls, so an `http://` test URL will always fail regardless of filtering status.

---

## Running in production

### Gunicorn

```bash
gunicorn --config gunicorn.conf.py wsgi:application
```

### Docker (self-hosted deployment)

For institutions without OpenShift or Kubernetes, the repository includes a ready-to-use Docker Compose setup with an nginx sidecar for SSL termination.

See **[DOCKER.md](docs/DOCKER.md)** for the complete step-by-step guide.

```bash
git clone <repo-url>
cd whatismyip
cp data/config.toml.example data/config.toml   # edit with your campus ranges
cp .env.example .env                            # set FLASK_SECRET_KEY and FLASK_SERVER_URL
# place your SSL cert/key in nginx/certs/
# edit nginx/nginx.conf — replace the two CHANGEME placeholders with your domain
docker compose up -d
```

### OpenShift

See **[OPENSHIFT.md](docs/OPENSHIFT.md)** for the complete step-by-step guide including S2I build setup, secret creation, PVC provisioning, and day-to-day operations.

The deployment uses `strategy: Recreate` (not RollingUpdate) because the metrics store is a SQLite database on a ReadWriteOnce PVC — two pods on the same volume would cause corruption.

### Kubernetes (general)

The app is designed for container deployment. Key points:

- Mount a PersistentVolumeClaim at `/data` — the app reads/writes `config.toml` and `metrics.sqlite3` there
- Inject credentials as environment variables from Secrets (see `.env.example` for the full list)
- The app self-bootstraps `data/config.toml` from `data/config.toml.example` on first start if the file is missing — populate the PVC after deployment to configure campus ranges
- Set `FLASK_SERVER_URL`, `FLASK_IPV4_SERVER_URL`, and `FLASK_IPV6_SERVER_URL` to your actual hostnames

---

## Adapting for your institution

Most content that refers to UNC can be found in these locations. Search for `CUSTOMIZE:` comments in the templates to find the exact lines.

### Templates (`whatismyip/templates/`)

| File          | What to change                                       |
| ------------- | ---------------------------------------------------- |
| `base.html`   | Institution meta tags, scripts, nav bar, and footer  |
| `home.html`   | Speedtest URL or card, JSON-LD organization info     |
| `faq.html`    | Q&A content and knowledge base links                 |
| `about.html`  | About text and IT department links                   |

### Static assets (`whatismyip/static/`)

| Path                                       | What to change                                      |
| ------------------------------------------ | --------------------------------------------------- |
| `logo/`                                    | Favicon set, web manifest, and app icons — replace  |
| `img/laptop-logo-transparent-cropped.png`  | Header logo — replace with your own                 |
| `img/UNCwebsite_textreatment_white.png`    | UNC wordmark in the footer — replace or remove      |

### Integrations

If your institution doesn't use Infoblox or Extreme XMC, the relevant modules can be removed or replaced with calls to your own IPAM/NAC systems: `infoblox.py` (`get_network`, `get_address_objects`), `extreme.py` (`get_nac_info`). The app handles failures from all external calls gracefully — a missing integration simply omits that section from the output.

The Meraki integration (`meraki.py`) is entirely opt-in — omitting `FLASK_MERAKI_API_KEY` disables it with no effect on other features.

The building lookup (`get_nit_building`, `get_nit_building_by_id` in `utils.py`) uses a UNC-specific internal API. Replace these functions with your own building directory API or remove them if you don't need building-level detail.

---

## Running tests

```bash
python -m pip install --require-hashes -r requirements-dev.txt

pytest tests/
pytest tests/ --cov=whatismyip --cov-report=term-missing   # with coverage
```

## Updating Python dependencies

`requirements.in` contains runtime dependency minimums. `requirements.txt` is the generated runtime lock, including transitive dependencies and package hashes; Docker and OpenShift source builds install this file. `requirements-dev.in` adds pinned development/CI tools and constrains runtime versions to the runtime lock. Its generated `requirements-dev.txt` includes both runtime packages and tools.

Use Python 3.12 and the locked development environment to regenerate the locks after editing either input file. Generate the runtime lock first:

```bash
python -m piptools compile --upgrade --generate-hashes --allow-unsafe --strip-extras --no-emit-index-url --no-emit-trusted-host --output-file=requirements.txt requirements.in
python -m piptools compile --upgrade --generate-hashes --allow-unsafe --strip-extras --no-emit-index-url --no-emit-trusted-host --output-file=requirements-dev.txt requirements-dev.in
python -m pip install --require-hashes -r requirements-dev.txt
python -m pip check
pip-audit --strict --require-hashes --disable-pip -r requirements-dev.txt
ruff check .
black . --check
pytest tests/ --cov=whatismyip --cov-fail-under=50 --cov-report=term-missing --cov-config=.coveragerc
```

Commit both input files and both regenerated locks together. Review version changes, audit the locks, and run the checks before rebuilding the application image. An existing production image retains its installed packages until it is rebuilt and deployed. A different Python minor version may require regenerated locks and separate validation.

---

## License

MIT License — see [LICENSE.md](LICENSE.md).

Copyright (c) 2022 William Whitaker, UNC Information Technology Services.
