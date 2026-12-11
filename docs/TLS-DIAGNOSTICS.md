# TLS certificate diagnostics

Campus clients can inspect campus and public websites. The feature is disabled
by default.

## Configuration and testing

Install the application dependencies into your development environment:

```bash
source .venv/bin/activate
python -m pip install --require-hashes -r requirements-dev.txt
python -m pytest
```

Enable the feature in your private `data/config.toml`, preserving the rest of
that file:

```toml
[tls_diagnostics]
enabled = true
```

IPv4 checks are available by default. Set `ipv6_enabled = true` in this section
only when the application server has outbound IPv6 connectivity. Otherwise the
connection selector is hidden with an IPv4-only explanation, and IPv6 API requests are rejected
before DNS, rate-limit allocation, or metrics recording. This setting is separate
from `FLASK_IPV6_SERVER_URL`, which controls browser access to the IPv6 endpoint.
An IPv6 client can still run IPv4 checks. Requested connections never silently
fall back to another address family.

The information page is available to all visitors when the feature is enabled.
Campus clients receive the form for checking campus and public targets. Off-campus
visitors see a campus/VPN explanation with no form, result controls, or diagnostic
script. The existing `[vpn].install_url` supplies an optional instructions link.
The page is private/no-store to prevent a cache from mixing these views.

The API requires a client address in `[campus].networks`, using the shared
`is_campus_ip()` function, and rejects outside callers before hostname parsing,
DNS, or rate-limit allocation. VPN users qualify when their egress address is in
the campus ranges. This is a network restriction, not user authentication.

There is no automatic localhost access bypass. A direct localhost request is off
campus under the normal configuration; a loopback proxy can report a campus
client using the same trust contract as the other campus-restricted features.
For browser testing, use a campus client or the established ingress path. Offline
tests use synthetic campus addresses without opening a network listener.

Client addresses use the same `get_client_address()` helper as the rest of the
site: the second-to-last `X-Forwarded-For` entry for a multi-entry header, the
single entry otherwise, and the peer when no header is supplied. Campus access
then uses the shared `is_campus_ip()` helper. There is no feature-specific proxy
allowlist. The existing deployment trust contract applies: ingress must supply
or sanitize forwarding headers and preserve this layout, and the backend must
not accept arbitrary Internet traffic directly. The feature applies no separate
inbound loopback policy;
`is_campus_ip()` validates and classifies the selected address. Rate limits use
that same client address.

Open `/tls-diagnostics` from an authorized campus client. The **Certificates**
navigation item appears when enabled. Set `enabled = false` and restart to hide
the page and API. Enter a hostname or HTTPS URL; URL paths are ignored and port
443 is the default. An explicit URL port can be any valid port from 1 to 65535.
Each check observes one resolved address in the selected family, not every CDN
endpoint. The service must accept direct TLS; STARTTLS upgrades are not tested.
A spinner accompanies the running status, and the Check button stays disabled
until completion, failure, or timeout. The status remains available to screen
readers; the decorative spinner is hidden from them.

Optional settings in `[tls_diagnostics]` retain these defaults when omitted:

| Setting | Default | Purpose |
| --- | --- | --- |
| `ipv6_enabled` | `false` | Allow IPv6 checks when server egress supports them |
| `timeout_seconds` | `10` | DNS/TLS time budget per check |
| `checks_per_minute` | `6` | Accepted checks per client, per minute |
| `global_checks_per_minute` | `30` | Accepted checks per process, per minute |
| `max_concurrent_checks` | `2` | Concurrent checks per process |
| `ca_bundle` | `""` | Certifi by default; a PEM file path replaces it |

## Search discovery

When enabled, the public information page allows indexing and includes the site's
standard canonical, social-preview, and WebApplication metadata. Off-campus
visitors and search crawlers receive the explanation without diagnostic controls;
checks still require a campus source address.

The sitemap and robots file use `SERVER_URL`. The sitemap includes this page only
when enabled, omits disabled or campus-only DNS Lookup pages, and excludes Site
Statistics and APIs. Page-specific `lastmod` dates live in
`whatismyip/templates/sitemap.xml`; update them for meaningful content or control
changes, rather than setting every page to each build date.

## Usage statistics

The existing metrics store records **Certificates** page visits, including the
off-campus information view. Each admitted check records its requested IPv4/IPv6
connection and one outcome: trusted path built, validation failed, or check could
not complete. DNS, destination-policy, and connection failures count as checks
that could not complete. Disabled, unauthorized, malformed, and rate-limited
requests, including requests for disabled IPv6 checks, do not count as executed checks.

The statistics page shows totals and outcome/connection tables using the same
window, daily aggregation, and retention as other diagnostics. The certificate
section appears when the feature is enabled or there are checks in the window.
Validation outcomes describe the configured trust-bundle check; they do not
establish browser acceptance or revocation status.

Metrics do not retain submitted hostnames, target/client addresses, certificate
data, or error messages. No unique-user or unique-site count is collected.

## Report behavior

The report keeps results, affected certificates, policy dates, and next actions
visible. Findings appear within the Certificate report summary and hide when
there are none. Connection metadata, policy evidence, and raw constraints are expandable. The
About section uses normal headings and paragraphs, matching DNS Lookup. Text exports retain these details.

The **Share** menu follows DNS Lookup: copy a check link, copy the complete results
as text, copy a summary image, or download a PNG. Complete text and supplied PEM
downloads are also available in the menu. Links contain only the normalized
hostname, HTTPS port, and requested address family; opening a link runs a fresh
check under the same campus/VPN access and rate limits. They do not retrieve a
saved report. Disabled IPv6 links explain the limitation without running an IPv4
check automatically. Images capture the completed check's timestamp, endpoint,
findings, policy notices, and chain summaries, including diagnostic limits and
an explicit note when details are omitted. Image creation happens locally in the
browser; unsupported or blocked image copying falls back to a PNG download.

- **Server-supplied chain:** the certificates captured from one TLS handshake,
  in handshake order, including invalid or unused certificates.
- **Validated trust path:** an offline path built from the observed leaf,
  supplied intermediates, and selected trust bundle. Sending a root does not
  grant trust; cross-signed certificates can produce another path. Desktop
  columns align corresponding cards, including expanded certificate details.
- **Validation and findings:** cryptography's WebPKI server policy checks the
  hostname, dates, signatures, constraints, and relevant extensions. Findings
  appear when there is a specific issue or information such as a supplied root.
  Severity labels use red for Issue, amber for Notice, and neutral styling for
  Info; message text keeps its normal color.
  An ordering warning identifies a supplied issuer that does not immediately
  follow its child, using issuer names and signature verification. It can appear
  even when path validation succeeds; missing issuers and unused trailing
  certificates do not by themselves establish an ordering problem.
  Currently valid certificates with seven days or less remaining get an amber
  “Expires in X days” badge and a warning in findings and text exports. Expired
  and not-yet-valid certificates remain red. Countdown days round up; the exact
  seven-day threshold uses the server check time. Warnings do not change path
  validation and are deduplicated across the two chain views.
  The default bundle is certifi; set `ca_bundle` to a local PEM path to replace
  it. This validation does not emulate every browser or OS.
- **Certificate and connection details:** public keys, signatures, SANs, dates,
  fingerprints, advertised URLs, and unverified embedded SCT timestamps are
  rendered as text. The report records the destination, SNI, TLS version,
  negotiated cipher, timing, and trust-bundle identity. It does not enumerate
  every endpoint, supported protocol, or cipher suite; observation requires
  TLS 1.2 or newer.
- **Chrome root rules:** exact certificate identities are checked against dated
  Chrome root data. Matches show version gates and SCT constraints; recognized
  future cutoffs are planning information. Rule branches are alternatives.
  Neither unverified SCTs nor the leaf's NotBefore date prove an exemption.
  Matching certificates carry badges linked to their policy explanation.
- **P-256 policy:** Google's December 3, 2026 announcement plans default distrust
  of P-256 (`secp256r1`) intermediate and root CA keys on March 15, 2027.
  This is separate from SCT constraints and from Google's recommendation to
  migrate website keys. The checker uses structured public-key fields, not
  names or signature hashes. Rollout and enterprise/private trust remain
  unverified.
- **Issuer notices:** attributed CA transition statements match exact public
  certificate fingerprints, including supplied intermediates when no path can
  be built. The inventory includes emSign TLS G1 root variants and InCommon
  OVG2C. Issuer-reported product cutoffs do not establish certificate revocation,
  CA-key compromise, or browser compatibility. Supplied-only matches are labeled
  separately from certificates used in the validated path.
- **Revocation and exports:** revocation is explicitly **not checked**, including
  OCSP/stapling, CRLs, and browser blocklists. No advertised certificate URLs are
  fetched. Copy/download the complete text report or supplied PEM chain. Reports
  and submitted hostnames are not persisted; API responses use
  `Cache-Control: no-store, private`.

Keep enterprise trust bundles and real inspection results in private operational
storage outside the public repository. CPython 3.11/3.12 uses a confined private
SSL adapter to obtain chains; 3.13+ has a public API. Unsupported runtimes fail
explicitly. Tests exercise actual TLS records and generated PKI failure cases.

## Campus operation and target policy

The campus-only checker can reach public or private hostnames, including RFC1918,
CGNAT, IPv6 ULA, and routed IPv6 translation addresses. Private addressing is not
an error and does not require an endpoint exception, target allowlist, or feature
flag. Custom HTTPS ports also require no per-port configuration.

The application server needs campus DNS and network routes to those services.
A visitor's VPN or VLAN does not change the server's resolver or routing view.
Make sure `[campus].networks` includes the campus client/egress ranges used by
wired, wireless, VPN, IPv4, and IPv6 users. Private addresses are not automatically
campus identities; membership still comes from the shared configuration.

The checker resolves the selected address family once, validates the answer,
and connects to the chosen numeric address with the original hostname as SNI.
It permits ordinary private and public unicast targets. It rejects loopback,
link-local, unspecified, multicast, and IPv4 broadcast targets. Link-local
services requiring an interface scope are outside this hostname-based check.
It sends only a TLS handshake: no HTTP request, proxy use, API credentials, or
certificate-advertised URL fetching.

Private PKI may use roots outside the default certifi bundle. Set `ca_bundle` to
a PEM trust bundle matching the managed devices you want to assess. A failed
validation still produces the supplied-certificate report; it does not prove
that devices using a different trust store reject the site. Sending a root never
grants trust.

Chain sizes, DNS/TLS time, client/process rates, and concurrent checks remain
bounded so the diagnostic does not monopolize the application. Limits are
process-local rather than shared across replicas or workers. Keep real inspection
results and enterprise trust bundles outside the public repository.

## Public-user access

Off-campus visitors can read the page's explanation, but inputs are not rendered
and the API rejects their checks before DNS or TLS work. There is no public
checking mode. Allowing off-campus users to perform checks
requires a separate access, destination, and deployment design that preserves
campus users' ability to inspect their internal services.

## Maintaining browser-policy evidence

The generic public policy snapshot lives in
`whatismyip/trust_policy_data/chrome.json`. It contains no campus inspection
results or deployment mappings. Refresh it deliberately during maintenance:

```bash
python scripts/update_browser_trust_policies.py
```

The updater reads only Chrome's official upstream textproto. It records the
source URL, retrieval time, and source SHA-256, and preserves versioned
constraint alternatives and unknown raw constraint fields. It does not query
sites. Snapshots older than 30 days, or dated in the future, are marked stale.
No match against stale data yields **unknown**. A known match remains visible
with its stale-data notice. An unavailable snapshot also yields **unknown**
without preventing the certificate report.

Chrome's upstream `main` branch can describe changes before stable release.
Version gates are shown explicitly; calendar rollout dates are not inferred.
This inventory is not a full history of removed CAs and does not turn a news
headline into a verified enforcement rule. Add other products only with their
own authoritative policy evidence and explicit scope.

`whatismyip/trust_policy_data/ca-notices.json` is a separately curated public
issuer-notice inventory. Review its source statements and certificate download
fingerprints deliberately, record the review date, and retain attribution.
Do not copy campus leaf certificates, screenshots, hostnames, or inspection
results into it. Name similarity never matches a notice. Notices are advisory,
and direct browser/OS policy evaluation remains separate.

`whatismyip/trust_policy_data/chrome-ca-key-policy.json` separately records the
primary Google announcement, planned CA-key deadline, scope, and review date.
The root-store updater does not refresh this announcement inventory. Review it
deliberately as Google's plan evolves. Unavailable or stale CA-key evidence
prevents an otherwise empty root check from becoming a positive policy result.
The record also links the Chromium verifier implementation. The root-store
protobuf contains per-anchor constraints; the P-256 non-leaf check is implemented
separately behind `kRejectNonLeafEcdsaP256ForKnownRoots` for paths issued by known
roots. The SCT inventory is therefore not a complete Chrome policy feed.
Use upstream data, verifier evidence, and primary Google announcements as the
authority; news coverage is background. A feature's presence on upstream `main`
does not establish that it is enabled in every installed Chrome version.
