# Changelog

All notable changes to this project will be documented here. This project follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) conventions.

## [Unreleased]

## [1.16.3] - 2026-12-11

### Added

- **Certificate result sharing** — a Share menu matching DNS Lookup offers fresh-check links, complete text reports, copyable summary images, and PNG downloads alongside the supplied PEM export. Links preserve the hostname, port, and connection family and require campus or VPN access to run. Images include the check timestamp, findings, browser-policy notices, chain summaries, and diagnostic limits; large summaries identify omitted details. Blocked or unsupported image copying falls back to a PNG download.

## [1.16.2] - 2026-12-08

### Changed

- **Certificate report and progress** — the check form follows DNS Lookup with a compact input card, no extra card heading, concise guidance, and consistent control/status styling. A spinner shows running checks, and findings appear within the report summary. Issue and Notice labels use accessible red/amber badges. Valid certificates with seven days or less remaining get an amber countdown in the chain views and text exports; expired certificates remain red.
- **FAQ guidance** — adds DNS Lookup, connectivity, speed-test comparison, and certificate questions using the established accordion and structured-data format. Clarifies the main page's Internet provider and Organization fields, and distinguishes aggregate usage data from operational logs.
- **Search discovery** — the public certificate explanation allows indexing and includes consistent canonical, social, and WebApplication metadata. Sitemap and robots URLs use the configured site URL, with enabled public pages and updated modification dates. Statistics and APIs remain excluded from the sitemap.

## [1.16.1] - 2026-12-08

### Fixed

- **IPv6 certificate checks** — default to disabled unless `ipv6_enabled = true` in `[tls_diagnostics]`. The page explains when IPv6 checks are unavailable, and the API rejects them before DNS or metrics work. IPv6 stack and route failures now identify the server limitation and suggest IPv4.

## [1.16.0] - 2026-12-08

### Added

- **TLS certificate diagnostics** — disabled by default, with checks restricted to campus clients using the site's shared source-IP checks. Off-campus visitors see connection instructions without diagnostic inputs. Inspects public and private campus hostnames, including RFC1918, CGNAT, and IPv6 ULA, with custom HTTPS ports. Compares supplied certificates with an offline validated trust path, showing certificate findings, algorithms, and browser policy signals, with text/PEM exports. Records page visits and aggregate check counts, connection families, and validation outcomes on Site Statistics without retaining targets or certificates. Checks use server-side DNS/routes and bounded resources; revocation is not checked. See [TLS diagnostics](docs/TLS-DIAGNOSTICS.md).
- **Browser trust policy reporting** — matches certificate identities against dated Chrome root data and attributed CA transition notices, and separately checks Google's announced P-256 CA-key policy. Shows affected certificates, SCT/version rules, upcoming deadlines, and distinct website-key recommendations. Results are advisory; missing or stale required policy evidence prevents a “no matching restriction” result.

### Changed

- **Configuration example** — focused on deployment choices, with optional tuning defaults documented separately.
- **Development dependencies** — raised the FileLock minimum to 4.3.0 to address known advisories in the development lock.

## [1.15.1] - 2026-11-06

### Fixed

- **Diagnostic HTML escaping** — hostnames, PTR records, DNS-server lists, NAC fields and warning attributes, wireless signal values, and Leaflet popup labels now render upstream data as text. The initial server-rendered IP address also escapes request-derived values while preserving its line-break hints.

### Added

- **Browser dependency security checks** — added an exact-version inventory with SHA-256 hashes for the vendored assets and a GitLab CI check against OSV. The check fails on affected dependencies, asset mismatches, or unavailable/incomplete advisory responses; it requires no npm installation or frontend build.

### Changed

- **MDB browser library maintenance** — upgraded the vendored MDB Free CSS and JavaScript from 6.4.2 to 9.3.0. The home-page details toggle and FAQ accordion now use MDB's component initialization attributes and the UMD bundle, preserving direct browser loading without a frontend build step.
- **Other browser libraries** — upgraded jQuery from 3.7.1 to 4.0.0, Chart.js from 4.4.4 to 4.6.1, and Font Awesome Free from 6.7.2 to 7.3.1 using verified official distributions. Updated the icon CSS and WOFF2 fonts together, removed obsolete TTF fonts, and included upstream licenses and available JavaScript source maps. Leaflet remains at 1.9.4, the latest stable release.
- **Leaflet distribution provenance** — replaced the CDN-generated minified copies with the official 1.9.4 JavaScript and CSS distributions and included the upstream license and source map, keeping the existing asset URLs.
- **NAC client diagnostics** — replaced a constant-expression `eval` used for caller-name logging with direct stack inspection.
- **Theme and accessibility compatibility** — the initial theme and subsequent theme changes now also set MDB's theme attribute. Dark-mode accordion arrows and keyboard focus indicators remain visible against the site's custom card surfaces; obsolete standalone dark stylesheets and superseded source maps were removed.
- **Python dependency maintenance** — raised runtime dependency minimums to include published security fixes for DNS parsing, HTTP/TLS handling, Brotli decoding, certificate trust, and package installation. Runtime and development installs now use generated locks with exact versions and package hashes; `requirements.in` and `requirements-dev.in` contain the editable dependency inputs.
- **Build and CI consistency** — Docker and GitLab CI now target Python 3.12.16. CI tools use a shared development lock with updated Black, pytest, Ruff, and pip, and the dependency audit checks the complete development lock, including runtime packages.
- **Maintenance documentation** — documented lock regeneration and installation, corrected outdated Python prerequisites, and updated the project guide to reflect production v1.15.0.

## [1.15.0] - 2026-10-27

### Added

- **Hostinfo polling safeguards** — `/hostinfo` now uses a configurable, burst-tolerant token bucket with per-client and process-wide limits. Excess requests return `429` with `Retry-After` before DNS, geolocation, IPAM, NAC, or metrics work begins; in-process client state is capped and stale entries are removed lazily.
- **Geolocation outage protection** — successful ip-api.com results use a configurable cache lifetime, failures are cached briefly, and repeated upstream failures open a process-wide circuit breaker. One recovery probe is permitted after the cooldown, with exponential cooldowns for continuing failures.
- **Rate-limit recovery UI** — the home page recognizes `/hostinfo` HTTP 429 responses, honors `Retry-After`, and retries only the affected IPv4 or IPv6 lookup. Successful protocol results stay visible; after two automatic attempts an accessible Retry button replaces the previous misleading "Not supported" state. Downloaded reports now also keep connectivity results attached to the correct protocol when IPv6 served the page.
- **Rate-limit observability** — `/hostinfo` records per-client throttling at info level and process-wide throttling at warning level, including the affected client and retry delay. Repeated events are suppressed for one minute so abusive polling cannot flood application logs.

### Changed

- **Geolocation request bounds** — ip-api.com requests now use separate configurable connect and read timeouts and handle all Requests transport errors, including connection timeouts, inside the geolocation helper.
- **API FAQ guidance** — the direct `/hostinfo` API answer now tells automated clients to cache responses, avoid frequent polling, and honor `Retry-After` when rate limited.

## [1.14.1] - 2026-10-16

### Added

- **Connectivity and speed-test structured data** — the Connectivity page now identifies its browser-based diagnostics as a `WebApplication`. The Speed Test page identifies itself as a UNC ITS-published `WebPage` whose `mainEntity` is the Ookla-provided speed-test application, clarifying ownership while describing each page's purpose.

### Changed

- **Page-specific search metadata** — Speed Test, Connectivity, DNS Lookup, FAQ, About, and Site Statistics now provide keywords tailored to their own content instead of inheriting the home-page terms. Connectivity's standard, Open Graph, Twitter, and structured-data descriptions now explain that its browser-based tests can identify possible network or DNS access failures.
- **Accessible social previews** — the shared Open Graph and Twitter logo metadata now includes concise alternative text for assistive technology on supported social platforms.
- **Indexing controls** — 404 and 500 responses now use accurate error-specific search and social metadata plus `noindex, nofollow`. The optionally public Site Statistics page remains accessible but now uses `noindex, follow` and is omitted from the sitemap.

## [1.14.0] - 2026-10-16

### Added

- **DNS lookup result sharing** — the result view now has a Share menu for copying the reusable query link, copying a support-ready plain-text summary, copying a branded result image, or downloading the image as a PNG. Text and images are generated entirely in the browser; no DNS results are stored server-side. Browsers that cannot copy PNG data fall back to downloading the image.
- **DNS lookup structured data** — added `WebApplication` JSON-LD describing the supported record lookups, campus/public comparison, TTLs, response status, and query timing.

### Changed

- **DNS lookup search metadata and guidance** — the page title, description, Open Graph, and Twitter metadata now target DNS-record lookup intent. Crawlable guidance explains A, AAAA, CNAME, MX, TXT, NS, SOA, and PTR records plus the campus/public split-horizon comparison. The guidance is visible before and during a query, then hidden after successful results to keep the answer view focused; it returns if a query fails.
- **Python UTC handling** — metrics timestamps and their tests now use the Python 3.12 `datetime.UTC` alias in place of `timezone.utc`, satisfying current Ruff `UP017` checks without changing stored timestamp behavior.

## [1.13.0] - 2026-10-09

### Added

- **Configurable network notes** — a new `[[network_notes]]` section in `config.toml` maps IPv4 networks to a line of plain-text guidance, shown as a highlighted callout at the bottom of the home page status block and in the printed report when the visitor's IPv4 address matches. It is meant for shared NAT addresses such as an onboarding or guest SSID, where the status line alone can't tell the visitor what that network is for. When several entries match, the most specific network wins. The note is independent of the other status lines and needs no Infoblox data, so it works for off-campus ranges and for deployments without Infoblox.

## [1.12.0] - 2026-10-07

### Added

- **Zero Trust Access detection** — addresses on networks whose Infoblox `Purpose` is `Zero Trust Access` (the zero trust application connectors) now get their own status line, "You are connected through Zero Trust Access.", in place of the generic campus message, and the downloaded report labels the connection the same way. The internet path check also recognizes these networks: when internet traffic leaves by a different address than the connector, the page explains that only campus applications go through Zero Trust Access and shows the address the rest of the traffic uses.

## [1.11.5] - 2026-10-06

### Added

- **Pre-aggregated daily metrics** — completed days are folded once into a `metrics_daily` summary table, and the Site Statistics page sums those rows instead of re-reading the underlying events on every cold build. Today's partial day is still read live and merged in, so the figures shown are unchanged and stay correct even while a rollup is catching up.
- **Daily maintenance pass** — one background task rolls up complete days and applies the retention policy, logging both the days rolled up and the number of rows pruned. It runs in a short-lived thread rather than inside a request, so no visitor waits on it, and a fresh deployment folds in its entire retained history in a single pass.

### Changed

- **Metrics database indexes** — the eight single-column indexes on `metrics_events` are replaced by one composite index on `(event_type, created_at)` matching how every dashboard query actually filters. Six of the old indexes were never chosen by the query planner while costing roughly 99 MB of file size and a B-tree write on every recorded event. Existing databases migrate automatically at startup; run `VACUUM` once afterwards to reclaim the freed space on disk.
- **Metrics store preparation at startup** — the schema check and one-time index migration now run while the application is starting, rather than inside the first request that needs them. On a large database the migration can exceed the OpenShift route's 30-second timeout and return 504 to whoever happened to load the page first; running it during startup keeps that cost inside the deployment window, before the readiness probe passes. The migration logs its own duration, and a failure is non-fatal — the existing lazy path still retries.
- **Daily chart aggregation** — the lookup and page-view series are grouped by hour in SQL and converted to local dates in Python, rather than converting every matching row individually. Daylight-saving transitions fall on whole hours, so the results are unchanged.
- **Gunicorn concurrency model** — `gunicorn.conf.py` now runs one threaded worker with an explicit request timeout, instead of inheriting the defaults of a single synchronous worker and a 30-second limit under which one slow request blocked all others and an overrun killed the worker before it could populate its cache. Concurrency is provided by threads rather than additional processes so that the geolocation cache, the DNS lookup rate limits, and the dashboard cache remain shared; running multiple processes would have given each its own copy and effectively multiplied every one of those limits by the process count.
- **Python 3.12 runtime** — the Docker base image and the CI pipeline now build and test on Python 3.12, matching the OpenShift build base. The `ipaddress` requirement has been dropped: it is a backport of the standard library module for Python 2, nothing depends on it, and the standard library version was already the one being imported. Keeping it risked a future image layout silently substituting its older `is_global` semantics, which the campus-network and geolocation checks rely on.
- **Tie ordering in breakdown tables** — values with equal counts are ordered by name instead of by whatever order the database returned, so repeated page loads list them consistently.

### Fixed

- **Site Statistics load time and timeouts** — the page could exceed the router's 30-second limit and return a gateway timeout. Two separate causes. It copied the entire metrics database into memory before querying, which scaled with total file size rather than with the 30-day window on display: at 367 MB that read every byte and peaked near 500 MB of memory, against a 512 MiB container limit. It then aggregated hundreds of thousands of rows on every cold build, which on a CPU-constrained pod cost over 40 seconds. The dashboard now sums pre-aggregated daily counts and peaks around 60 MB, with the same figures as before.
- **Retention never being applied** — rows past the retention period were only deleted during application start-up, so on a container left running for weeks the database grew without bound. Pruning now happens as part of the daily maintenance pass.
- **Geolocation cache eviction under concurrent requests** — evicting the oldest entry at capacity could raise `KeyError` or `RuntimeError` when two requests reached the capacity check together. Eviction is now guarded; cache reads remain lock-free.

## [1.11.4] - 2026-10-01

### Changed

- **DNS statistics aggregation** — the three DNS lookup summary calculations now share one query against the existing in-memory metrics snapshot and continue to use the established dashboard cache.
- **Campus DNS Security statistics** — DNS security results now record campus status using the existing trusted client-address logic, and the dashboard excludes off-campus and historical unclassified results from this campus-specific chart.

## [1.11.3] - 2026-10-01

### Added

- **Shareable DNS lookups** — completed queries now offer a high-contrast Get link button that copies a URL containing the DNS name and record type; opening the link runs a fresh lookup using the recipient's available campus or Internet DNS view.

## [1.11.2] - 2026-10-01

### Fixed

- **DNS lookup dark-mode form contrast** — the query labels, help text, text field, record selector, placeholder, select arrow, Query button, autofill, and focus states now use accessible shared theme colors in both light and dark modes.

## [1.11.1] - 2026-09-30

### Added

- **CNAME chain ordering** — DNS answers now follow discovered aliases from the first CNAME through each intermediate name to the final address or record.

### Changed

- **Human-readable DNS TTLs** — remaining cache lifetimes are displayed as seconds, minutes, hours, or days as appropriate, with the exact number of seconds available on hover.

## [1.11.0] - 2026-09-30

### Added

- **DNS lookup comparison page** — added `/dns-lookup`, which queries configured campus and public recursive resolvers concurrently and presents their records in one comparison table with remaining TTLs, response status, and query latency.
- **Split-horizon access controls** — internal DNS answers are campus-only by default, enforced by `/api/dns-lookup`; the page can remain public or be restricted entirely through `data/config.toml`.
- **Negative caching diagnostics** — NXDOMAIN and empty responses include the RFC 2308 negative-cache TTL derived from the authority SOA record when available.
- **DNS lookup safeguards** — resolver addresses and allowed record types are configuration-controlled, query input is validated, requests have bounded timeouts, TCP fallback is supported for truncated UDP responses, and per-client rate limiting is applied.
- **DNS resource bounds** — added a 16 KiB request limit, process-wide query rate and concurrency limits, a reusable bounded worker pool, and explicit DNS answer record/data caps with a visible truncation notice.
- **DNS lookup usage metrics** — DNS comparison executions are counted without retaining queried names and displayed in Site Statistics with campus/off-campus usage and matching, different, public-only, or incomplete outcomes.

### Changed

- **Navigation and sitemap** — added the DNS Lookup page to the primary navigation when enabled and to the public sitemap.

### Fixed

- **DNS lookup form alignment** — aligned the domain field, record-type selector, and Query button from their label rows and normalized their heights so the help text and MDB control defaults no longer create visibly uneven controls.
- **DNS error disclosure** — detailed resolver and socket failures are now logged server-side while clients receive a generic error message.

## [1.10.5] - 2026-07-31

### Documentation

- **Project guidance for AI coding assistants** — added `AGENTS.md` with the application architecture, configuration conventions, frontend concurrency patterns, accessibility requirements, and release practices needed to work safely in the repository.
- **AI-use disclosure** — added `AI.md` documenting the project's human-led use of AI-assisted development.
- **Frontend architecture references** — added `docs/js-execution-flow.md` and `docs/intro-message-matrix.md` to document the dual-stack JavaScript execution flow, shared callback state, and possible introductory status messages.

## [1.10.4] - 2026-07-29

### Accessibility

- **Formal WCAG 2.2 AA approval** — Sherose Badruddin of the UNC Digital Accessibility Office confirmed the remediation changes and resolved TeamDynamix ticket 427971 on 2026-07-29, stating that the website is now WCAG 2.2 AA compliant.

### Fixed

- **Home: IP address not announced by screen reader** — the IP address copy cards used `aria-label` to describe the copy action, which replaced the element's accessible name and hid the actual IP address from screen readers. Changed both cards to `aria-labelledby` (pointing to the address `<h2>`) so the IP is announced as the element name, with a visually-hidden copy hint added as `aria-describedby`.
- **FAQ: accordion heading hierarchy incorrect** — accordion item headings were marked as `<h2>`, the same level as the section labels ("What you see", "Campus network", etc.), producing a flat heading tree under the page's `<h1>`. Changed all 13 accordion headers to `<h3>` to reflect the correct H1 → H2 (section) → H3 (question) hierarchy.
- **Speed Test: Ookla widget trademark text insufficient contrast** — the Ookla Speedtest Custom embed rendered its trademark attribution line in Carolina Blue (#4b9cd3), which fails WCAG AA for small text against white (~2.8:1). Updated the widget accent color to #0077b6 (~4.9:1) via the Speedtest Custom configuration dashboard.

## [1.10.3] - 2026-07-26

### Fixed

- **Footer link colors broken** — the `a:not(.btn)` body link rule introduced in v1.10.2 had equal specificity to `.main-footer a`, causing it to override the footer's white link color. Fixed by scoping the body link underline rule to `main a:not(.btn)`, which naturally excludes the footer (a sibling of `<main>`) without any specificity workarounds.

## [1.10.2] - 2026-07-26

### Added

- **VPN Group displayed in network config card and report** — the "VPN Group" Infoblox extensible attribute is now collected from the network record and shown in the Network Configuration card and downloadable report alongside Purpose. Appears only when the EA is populated (VPN networks).
- **Network Purpose displayed in network config card and report** — the "Purpose" EA (e.g. `VPN`, `Wireless`) is now shown as a data row in the Network Configuration card and downloadable report. It was previously used only for logic (main status line wording, NAT sub-line variant) but never surfaced directly to the user.

### Fixed

- **iCloud Private Relay / proxy notice for single-stack and dual-stack same-status clients** — previously the iCloud Private Relay and VPN/proxy sub-line only appeared when IPv4 and IPv6 disagreed on campus status (mismatch case). Clients where both protocols go through the same relay (dual-stack) or where only one protocol is available (single-stack) received no notice. `checkProxyNotice()` now fires from all four callback paths (IPv4 success/error, IPv6 success/error) and waits for both protocols to settle (`ipv4Resolved` and `ipv6Resolved` flags) before running, ensuring the full picture is available and eliminating a race condition where the proxy notice and mismatch note could both appear simultaneously when IPv6 responded before IPv4.
- **iCloud detected via `org` field** — iCloud Private Relay reports `isp = "Fastly, Inc."` or `"Akamai Technologies"` but `org = "iCloud Private Relay"`. All relay checks now test both the `isp` and `org` fields.
- **Cloudflare WARP now detected as proxy** — Cloudflare WARP sets `org = "Cloudflare WARP"` but may not set the `proxy` flag. Relay detection now includes `/cloudflare warp/i` in the org check across `checkProxyNotice()`, `checkAddressMismatch()`, and the NAT sub-line suppression in `renderNATResult()`.
- **NAT sub-line suppressed for relay clients (expanded)** — the NAT suppression in `renderNATResult()` now checks both the IPv4 and IPv6 results (previously only IPv4) and also short-circuits on `proxyNoticeShown`. This prevents the NAT "different address" sub-line from appearing alongside the proxy notice when the relay marker is only visible on one protocol.
- **Main status line not showing VPN when IPv4 has no IPAM match** — when the IPv6 protocol matches a VPN network in IPAM but the IPv4 address has no matching network (null purpose), the IPv4 `set_intro_text()` call was overwriting the VPN message with "connected to campus network." The update path now skips if the element has already been resolved with a specific purpose.
- **Print report primary/secondary address labeled by default protocol** — the report always labeled IPv4 as "Primary Address" and IPv6 as "Secondary Address" regardless of which protocol loaded the page. "Primary" is now the protocol that connected the user (`default_version`), and NAC, Meraki, and building detail sections continue to read from the IPv4 endpoint (the only source for those details).
- **VPN install button underlined** — the accessibility body-link underline rule added in v1.10.1 (`a { text-decoration: underline }`) was overriding Bootstrap's button reset on anchor elements styled as `.btn`. The rule is now scoped to `a:not(.btn)` so button-styled anchors are not underlined.

### Code quality

- **`test_ipv4_url` / `test_ipv6_url`** — renamed from `test_primary_url` / `test_secondary_url` to reflect that these functions always test the IPv4 and IPv6 endpoints respectively, regardless of which protocol is the default.
- **`reportDataIPv4` / `reportDataIPv6`** — renamed from `reportDataPrimary` / `reportDataSecondary` for the same reason; the variables always hold the IPv4 and IPv6 API responses.
- **Sub-line slots moved to initial HTML** — `#intro-main-status` and the three sub-line slots (`#intro-sub-nat`, `#intro-sub-mismatch`, `#intro-sub-proxy`) are now declared directly in `home.html` with the loading spinner as the initial content. `set_intro_text()` is now a pure update with no DOM-creation responsibility, and the sub-line slots are available in the DOM from page load rather than created on first AJAX response.
- **`rPrimary` / `rSecondary` in `downloadReport()`** — renamed from single-letter `r` / `r2` for clarity. `r4` and `r6` are retained as explicit protocol-keyed references for sections that must always read from a specific endpoint.

## [1.10.1] - 2026-07-24

### Changed

- **Print Report button size** — normalized to standard primary button size; the `(PDF)` suffix now renders at the same font size as the rest of the button label.
- **Run Again button size** — removed `btn-sm`; now renders at standard primary button size matching other buttons on the site.

### Accessibility

Self-audit with a WCAG contrast checker browser extension following the v1.10.0 production release.

- **Body link contrast and underlines** — light mode link color changed to `#2e6da4` (4.96:1 on white, 4.96:1 on light-blue card backgrounds); dark mode link color changed to `#d0e9ff` (11.6:1 on dark navy, 4.68:1 on muted card backgrounds). Body links are now underlined, consistent with its.unc.edu and satisfying WCAG 1.4.1 without relying on color alone. Footer and navbar links retain no-underline treatment.
- **ITS System Status indicator** — the overall status label on the connectivity page converted from Bootstrap text-color utility classes to the same `conn-badge-*` chip system used by the connectivity test results, bringing contrast ratios in line with those already documented for the test badges.
- **FAQ section label dark mode colors** — dark mode color overrides added for the text-primary, text-warning, and text-info section label variants; text-success already had an override. All four variants now achieve ≥ 4.5:1 contrast on the dark navy background.
- **IP address bar label background** — the IPv4/IPv6 badge inside each address bar changed from a semi-transparent overlay (`rgba(0,0,0,0.35)`) to opaque navy (#13294B), making the contrast accurately measurable and achieving 14.5:1 against white text.
- **Primary button dark mode** — hover and active states reworked so the button remains visually distinct against the dark navy page background; uses bolin creek (#2C5080) fill with a 2 px carolina blue border.

## [1.10.0] - 2026-07-24

### Added

- **VPN suggestion card** — off-campus visitors see a "Campus VPN" card in the More Details section (right column) with a link to the VPN installation guide. The card appears when `install_url` is set in the new `[vpn]` section of `config.toml` and is hidden entirely for on-campus visitors and those already connected through the campus VPN. An optional `networks` list can identify VPN egress IPs when they fall outside campus ranges.
- **SSID descriptions in the Wireless Connection card** — campus wireless users see a description and intended-usage line beneath their detected SSID. Descriptions are defined in `[[wireless.ssids]]` blocks in `config.toml` keyed by SSID name. Networks marked `expected = false` (guest or legacy SSIDs) display their description in amber to signal the visitor may want to switch to a better network. Both sections are optional; the card is unchanged if no entries are configured.
- **Simulate mode — `oncampus` and `offcampus`** — simulate mode now uses named modes instead of IP-version numbers. `?simulate=oncampus` renders a complete dual-stack campus wireless visitor (eduroam, Meraki, building map, DNS security active). `?simulate=offcampus` renders a dual-stack residential ISP visitor with the campus VPN card visible in More Details and DNS security shown as inactive. Both modes are fully self-contained: no external API calls are made for DNS, EDNS, or security filtering — all values are injected client-side. Legacy `?simulate=4` and `?simulate=6` continue to work and fall back to `oncampus` data.
- **Atlassian Statuspage integration on the connectivity page** — when `url` is set in the new `[status_page]` section of `config.toml`, the connectivity page fetches live data from `<url>/api/v2/summary.json` and displays a status card below the target tests. The card shows the overall status indicator and lists any active incidents with impact badge, title, current status, and a plain-text excerpt of the latest update. Scheduled maintenances are intentionally excluded. The section is hidden if the fetch fails. Leave `url` empty to disable.

### Changed

- **Solid-fill primary buttons** — the VPN install link and the connectivity page Run Again button now use the filled `btn-primary` style (UNC carolina blue with white text) instead of `btn-outline-primary`, matching the existing Report button treatment.
- **ITS System Status removed from connectivity targets** — replaced by the richer Statuspage widget; the footer link continues to provide direct access to the full status page.

### Accessibility

Remediation based on an external WCAG 2.2 review of v1.9.

- **Section headings** — section label elements on the FAQ page (four category headings) and the Site Statistics page (three section headings) changed from `<p>` to `<h2>`. Visual appearance is unchanged.
- **IP address button focus contrast** — the focus outline was previously white (invisible on white backgrounds). Replaced with a navy (#13294B) outline in light mode (>16:1 contrast); dark mode retains white.
- **Primary button focus contrast** — all primary buttons (More Details, VPN install, Run Again) now render an explicit `focus-visible` outline — navy in light mode, light blue (#B7D7ED) in dark mode — replacing the low-contrast browser-default ring.
- **Page heading contrast** — page headings and large statistical numbers in light mode changed from Carolina blue (#4B9CD3, 2.99:1) to a darker brand blue (#2C5080, 7.86:1 against white). Dark mode is unaffected.
- **Connectivity status badges** — status labels (Reachable, Timed out, Unreachable) are now rendered as badge chips with accessible background/text color pairs. Light mode contrast ratios: 10.3:1, 6.8:1, and 9.9:1 respectively. Dark mode ratios all ≥ 5:1.
- **Report button label** — button text changed to "Print Report (PDF)" with a print icon. The `aria-label` reads "Print connection report (saves as PDF)" and a tooltip explains the print-dialog workflow.
- **Map accessibility** — the map footer label is now marked `aria-live="polite"` so screen readers announce the location when it appears. The map element's `aria-label` is updated dynamically with the campus building name, wireless access point identifier, or approximate IP location (city and country).
- **Speed Test page subheading** — subheading now describes the server selector and its position relative to the Go button before users tab into the iframe, mitigating the inability to reorder controls inside the third-party Ookla embed.
- **Connectivity page subheading** — subheading updated to read "Tests run automatically when the page loads — no action needed. Use Run Again to retest at any time," clarifying page behavior for screen reader users before they encounter the Run Again button.
- **Site Statistics charts** — visually-hidden data tables added behind the three canvas-only charts (IP lookups over time, Protocol version, Page views over time). The three pie charts already had visible data tables on the page.

## [1.9.5] - 2026-07-23

### Fixed

- **Metrics chart colors broken on theme switch** — chart colors were computed once at page load and baked into Chart.js instances, so toggling between light and dark mode left stale colors until a full page reload. All charts are now rebuilt via a `MutationObserver` on `data-theme` so colors update immediately when the theme changes.
- **IPv4/IPv6 colors mismatched between charts** — the stacked line chart and the Protocol version bar chart used independent color arrays, so the color assigned to IPv6 differed between the two. Both charts now derive colors from shared `colorIPv4`/`colorIPv6` variables, with the bar chart mapping by label rather than array position.
- **IPv6 color indistinct in dark mode** — in dark mode both IPv4 and IPv6 rendered as similar shades of medium blue. IPv6 now uses `#90C8E8` (light sky blue) in dark mode, giving the same clear lightness contrast as the light mode pairing of Carolina Blue vs dark navy.
- **Metrics page slow first load** — on OpenShift's NFS-backed PVC, each SQLite statement requires a lock round-trip to the NFS lock daemon, turning a simple 11-query dashboard into several seconds of network overhead. Three fixes applied: (1) the schema-check routine (`ensure_metrics_store`) now runs at most once per process lifetime via a module-level flag, eliminating ~20 DDL statements from every subsequent call; (2) the dashboard query pass now loads the entire database file into an in-memory SQLite instance via `backup()` before running queries, replacing many small NFS-locked random reads with a single sequential file read; (3) the in-memory cache check was moved before any database access so cached responses involve no I/O at all.
- **Metrics data retention and cleanup** — rows were never deleted, causing the database to grow without bound. `ensure_metrics_store` now prunes both tables to a configurable retention window (`METRICS_RETENTION_DAYS`, default 90 days) on process startup. This keeps the file small and the `backup()` read fast over time.
- **Metrics dashboard fully windowed** — all stat cards, breakdown tables, and charts now reflect the same `METRICS_TIME_WINDOW_DAYS` window (default 30 days). Previously the total lookup counts and all breakdown tables (ISP, org, country, DNS, etc.) scanned the full database with no date filter, so numbers were all-time rather than matching the 30-day charts. The "Page views all time" card title has been corrected to match.

### Changed

- **Metrics window and retention configurable via `config.toml`** — `window_days` and `retention_days` are now settable in the `[metrics]` section of `config.toml`, allowing adjustment without a code redeploy. Defaults remain 30 days (window) and 90 days (retention). `config.toml.example` documents both keys with usage notes.

## [1.9.4] - 2026-07-21

### Fixed

- **Intro status sub-line race condition (IPv6-default path)** — when the browser's default connection is IPv6, the primary (IPv4) callback previously never called `set_intro_text`, so the sub-line container was uninitialized at the time the external IP lookup completed. If the ipify response arrived before the secondary callback, the "Your internet traffic exits via…" sub-line was appended to the spinner element and then wiped when the secondary callback replaced the entire intro container. The primary callback now always seeds the intro status regardless of default version, so the container is always initialized before `checkNATType` resolves.

### Changed

- **IP lookups chart — stacked by protocol** — the "IP lookups over time" line chart is now a stacked area chart showing IPv4 and IPv6 as separate layers. The total height per day is unchanged; the IPv6 contribution is visible as a darker navy band at the bottom with the light-blue IPv4 area stacked above. Tooltip shows each protocol's count and a total footer. A legend is shown top-right.
- **Metrics page views tracked** — visits to the `/metrics` dashboard are now included in the page views breakdown table and over-time chart alongside Home, About, FAQ, Speed Test, and Connectivity.
- **Page views chart visual balance** — the page views card body uses a flex-column layout so the chart fills the available height and better aligns with the breakdown table card beside it.
- **Metrics query consolidation** — the three separate `COUNT` queries for total, on-campus, and off-campus lookup totals are now a single aggregation query, reducing table scans from three to one on each cache miss.

## [1.9.3] - 2026-07-21

### Fixed

- **Intro status sub-line race condition** — the "Your internet traffic appears to use a different address" line was intermittently wiped when the IPv6 callback fired and called `set_intro_text` after the external IP lookup had already appended the sub-line. The main status message is now updated in place rather than replacing the full container, so appended sub-lines are preserved regardless of callback timing.

### Changed

- **Metrics charts exclude current day** — the IP lookups and page views over time charts now show only complete days, ending at yesterday. Today's partial count is no longer the final data point, eliminating the misleading drop at the right edge of both charts.
- **Metrics cache TTL extended** — the dashboard aggregation cache increased from 5 minutes to 30 minutes. Complete-day data is stable until midnight, so the prior 5-minute TTL was unnecessarily frequent for a dataset of this size.
- **Simulate mode additions** — simulated network configuration now includes a contact name, and the network CIDR, subnet mask, and gateway are corrected to be consistent with the simulated device address.

## [1.9.2] - 2026-07-19

### Added

- **Network Contact row** — the Network Configuration card now shows the network administrator name (sourced from the Infoblox "Administrator" extended attribute) when present. The row is hidden when no contact is recorded.

### Changed

- **Wireless Connection card row order** — rows reorganized into four logical groups: connection state (Last Seen, Client MAC, Status, Signal RSSI, Signal/Noise), identity (User, SSID, VLAN), device details (Capabilities, Manufacturer, Device, OS), and infrastructure (Access Point, AP MAC, AP Model, Controller).
- **EDNS Client Subnet display** — now formatted the same as Internet DNS Provider: organization on the first line, country on the second, IP on the third. Previously the raw "Country - Organization" string was displayed unsplit.
- **About page** — removed the "Further detail is available via NIT" list item; it is only relevant to authorised staff and adds noise for general users.
- **Simulate mode** — DNS and EDNS rows now inject static campus-realistic data instead of making a live ip-api.com call; the simulated network range, subnet mask, and gateway are now self-consistent with the device address; all infrastructure addresses and identifiers use RFC 5737 documentation values (`192.0.2.x`) and locally-administered MACs; real external IP no longer leaked via the NAT egress message.

### Documentation

- **Simulate mode documented** — `README.md` now includes a dedicated section explaining `?simulate=4` / `?simulate=6`, what the simulated session covers, and that it is safe to use in production for demos.
- **Detection flow extracted** — the 4-step enrichment pipeline and field source table moved from `README.md` to `docs/ARCHITECTURE.md` to keep the README focused on setup and deployment.
- **Deployment guides moved** — `DOCKER.md` and `OPENSHIFT.md` relocated to `docs/` to reduce root-level clutter; README links updated.
- **Screenshot updated** — README hero image updated to `docs/whatismyip.jpeg`.

## [1.9.1] - 2026-07-13

### Changed

- **Metrics dashboard terminology** — "visits" replaced with "lookups" throughout the IP lookup stat cards, table column headers, and chart tooltips. DNS card column headers changed from "Tests" to "Lookups" for consistency. Page view data retains "views".
- **Metrics dashboard sections reorganised** — Connection origin and Network type cards moved from the Network section into Visitors (where they conceptually belong). The remaining section renamed from "Network" to "DNS", now containing only the Campus DNS Security and Internet DNS provider cards.

## [1.9.0] - 2026-07-13

### Added

- **Page view tracking** — a new `page_views` SQLite table records a timestamped entry on each visit to Home, About, FAQ, Speed Test, and Connectivity. `/health` visits are excluded.
- **Page views over time chart** — the `/metrics` dashboard now shows a windowed daily line chart of page views alongside the existing IP lookup trend, and an all-time breakdown table (page, views, share) below it.
- **Dedicated `/health` endpoint** — lightweight plain-text `200 OK` with no template or database overhead, for liveness and readiness probes. Replaces the previous `/about` probe target. Docker Compose healthcheck updated to use it; OpenShift probe will be updated once this version reaches production.
- **OpenShift deployment guide** — `OPENSHIFT.md` covers the full deployment workflow: S2I build setup, secret creation for all integrations, PVC provisioning, Route setup, config.toml upload, and day-to-day operations (logs, rollback, backup). Includes notes on the Recreate strategy requirement (SQLite + ReadWriteOnce PVC) and dual-stack DNS setup.
- **`openshift/deployment.yaml`** — clean deployment manifest derived from the UNC production deployment: runtime metadata stripped, `CHANGEME` placeholders for institution-specific values, all optional integration secrets marked `optional: true`, and probes targeting `/health`.
- **`openshift/pvc.yaml`** — PersistentVolumeClaim manifest for the data directory.

### Changed

- **Metrics dashboard layout** — Traffic section reorganised into two balanced rows: IP lookups over time + Protocol version (row 1); Page views over time + Page views breakdown table (row 2). The lookup trend chart is now labelled "IP lookups over time" to clearly distinguish it from page view counts.

## [1.8.0] - 2026-07-11

### Added

- **Docker deployment support** — the repository now ships a production-ready Docker Compose configuration so other institutions can run the tool without OpenShift or Kubernetes. Includes a minimal `Dockerfile` (Python 3.11-slim, non-root `appuser`, gunicorn), a `docker-compose.yml` with an nginx sidecar for SSL termination, and a sample `nginx/nginx.conf` with HTTP→HTTPS redirect and correct `X-Forwarded-For` passthrough. The Flask container is on an internal Docker network only (no host port binding); only nginx ports 80 and 443 are published externally.
- **`DOCKER.md`** — comprehensive step-by-step deployment guide written for network teams with Docker experience but without Python development background. Covers setup, SSL certificates (including self-signed for testing), environment variables, all optional campus integrations (Infoblox, XMC, Meraki), day-to-day operations (logs, update, backup), branding customization, and troubleshooting.
- **`nginx/certs/` directory tracked** — the directory is now committed (via `.gitkeep`) so a fresh clone has the expected bind-mount path in place; actual certificate files (`*.pem`, `*.key`, etc.) remain gitignored.

## [1.7.4] - 2026-07-10

### Fixed

- **X-Forwarded-For single-IP crash** — `get_client_address` raised `IndexError` when the header contained exactly one IP address (the common single-proxy case). The else branch now correctly falls back to `fwd_list[0]` instead of `fwd_list[-2]`.
- **MAC address validation before GraphQL interpolation** — `getMacAddress` and `getEndSystemByMac` in the XMC NBI client now reject values that do not match the expected MAC format before inserting them into the GraphQL query string, preventing injection from a malformed internal data source.
- **Unbounded string input on `/dns-result`** — `dns_ip`, `dns_geo`, `edns_ip`, and `edns_geo` fields posted by the client are now truncated to a maximum length (64 / 200 chars) before being stored in the metrics database, preventing disk exhaustion from a flood of large payloads.
- **ip-api.com rate limit handling** — geolocation results are now cached in memory per IP for 5 minutes (up to 1,000 entries), reducing external API calls for repeat visitors. HTTP 429 responses from ip-api.com now log a distinct warning including the window reset time (`X-Ttl` header) instead of the generic failure message.
- **DNS test error visibility** — browser-side DNS provider test failures now display "Unavailable" in the DNS row instead of leaving it blank.
- **IndexNow ping missing `/metrics`** — `scripts/indexnow_ping.py` now includes the Site Statistics page, matching all six URLs in the sitemap.
- **Sitemap date updated** — home page `lastmod` updated to 2026-07-10.

## [1.7.3] - 2026-07-08

### Changed

- **RSSI Fair/Poor threshold adjusted** — updated from −75 dBm to −70 dBm per wireless team guidance. Thresholds are now: ≥ −65 dBm Good, ≥ −70 dBm Fair, < −70 dBm Poor.
- **Internet DNS Provider display reformatted** — the provider string is now split across three lines in order: company name, country, IP address. Previously the single "Country - Company" string wrapped awkwardly mid-word.

## [1.7.2] - 2026-07-05

### Fixed

- **Leaflet map tile alt text** — Leaflet generates tile `<img>` elements with `alt=""` which Bing Webmaster Tools flags as missing alt. A MutationObserver now stamps `alt="OpenStreetMap tile"` on every tile image as it is added to the DOM, resolving the SEO notice.
- **Meta description length** — the home page meta description was 175 characters, exceeding Bing's 150–160 character limit. Trimmed to 153 characters without losing keyword coverage.

### Changed

- **DNS provider FAQ entry added** — new accordion question "What does the DNS provider check show?" explains the DNS leak test angle: on campus or VPN users should see UNC or Akamai (UNC forwards all DNS queries through Akamai for security filtering); seeing a home ISP instead indicates a DNS leak or misconfiguration. Includes scenarios for privacy DNS services. JSON-LD structured data updated to match.
- **Site meta tags updated for DNS detection** — keywords expanded to include "DNS leak test", "DNS provider", "DNS resolver"; descriptions across meta, Open Graph, and Twitter cards now call out DNS provider detection alongside DNS security filtering.
- **Home page and FAQ feature lists updated** — "What does this tool show?" sections on both pages now include Wi-Fi connection details and DNS provider detection as campus features. JSON-LD featureList updated to include "DNS provider detection" and "DNS leak test".
- **NAC redundant group description fields hidden** — the two raw group description fields from XMC are no longer shown in the NAC table since the same information is already present in the Groups row.
- **Wireless Connection card adds Last Seen and Client MAC** — the Meraki client search response already includes a last-seen timestamp and the client MAC address; both are now surfaced in the Wireless Connection card. The MAC displays a warning indicator if it does not match the MAC on record in IPAM, which can signal MAC randomization or an association mismatch.

## [1.7.1] - 2026-07-05

### Added

- **Device Address row in network configuration** — the IPv4 and IPv6 sections of the Network Configuration card now open with the detected device address as the first row, making it immediately clear which address the section describes.
- **Simulate mode clock sync** — the `?simulate=` API response now includes a live `server_time` timestamp so the clock synchronization check runs and displays correctly in demo mode without a real campus connection.

### Changed

- **More Details layout reorganized** — left column: Your Device → Campus Building → Network Access Control; right column: Network Configuration → Wireless Connection. Campus infrastructure is grouped on the left; network and wireless detail on the right. Column widths are fixed so the layout is consistent regardless of which cards appear.
- **Wireless Connection card now shows Aruba data** — when a campus device is on an Aruba wireless network (no Meraki enrichment), the SSID, access point name, AP MAC, and controller IP from the NAC record are now surfaced in the Wireless Connection card. Previously this data was buried in the NAC table.
- **NAC table restructured** — rows now render in a fixed logical order: Connected time → IP Address → MAC Address → NAC appliance fields (group, profile, appliance) → Policy → Reason → Groups → switch data. "Controller" relabeled "Wireless Controller" for clarity. Wired connections show Switch IP and Port; wireless shows Wireless Controller and AP MAC.
- **Signal quality display** — RSSI and SNR readings now use the same icon-and-color pattern as the clock sync indicator: a green check for Good, yellow warning triangle for Fair, and red X for Poor. Thresholds: RSSI ≥ −65 dBm / SNR ≥ 25 dB = Good; ≥ −75 / ≥ 15 = Fair; below = Poor.
- **Location row includes country** — the Location row in the address detail cards now reads "City, Region, Country" in a single row. The separate Country row has been removed.
- **Internal code organization** — Infoblox IPAM calls moved to a dedicated `infoblox.py` module, consistent with the existing Meraki and Extreme integrations. Off-campus visitors no longer trigger any campus-specific API calls.
- **Sitemap updated** — entries reordered to match navbar then footer order (Home → Speed Test → Connectivity → FAQ → About → Site Statistics); priorities aligned to decrease with nav position; `lastmod` dates updated.

### Fixed

- **NAC card blank in simulate mode** — `esc` was defined inside `buildNacDiagram` and not available in the AJAX callback that populates the NAC table rows. The NAC section now uses a locally-scoped `escHtml` helper, restoring correct display in simulate mode.
- **Redundant NAC group description fields hidden** — the two raw group description fields from XMC are no longer shown in the NAC table since the same information is already present in the Groups row.

## [1.7.0] - 2026-07-04

### Added

- **Cisco Meraki wireless enrichment** — when a campus device is connected to a Meraki AP, the server now optionally queries the Meraki Dashboard API to enrich the connection data. AP name lookup populates the connection diagram and feeds the existing building lookup flow. Client lookup retrieves manufacturer, device description, wireless status, SSID, VLAN, and capabilities. Both calls fail silently — Aruba clients and unconfigured deployments are completely unaffected. Enabled by setting `FLASK_MERAKI_API_KEY` and `FLASK_MERAKI_ORG_ID` environment variables.
- **Wireless Connection card** — Meraki wireless details (manufacturer, device, OS, user, status, SSID, VLAN, signal quality, AP model) are presented in their own dedicated card in the More Details section.
- **Wi-Fi signal quality** — the Wireless Connection card shows current signal strength (RSSI in dBm) and signal-to-noise ratio (SNR in dB), each labeled Good, Fair, or Poor. The same values are annotated directly on the dashed wireless link in the connection path diagram.

### Changed

- **More Details layout reorganized** — cards are now arranged with wireless-relevant information on the left (Wireless Connection, Your Device, Network Configuration) and campus infrastructure detail on the right (Network Access Control, Campus Building). This order better matches the information most wireless users are looking for first.

## [1.6.3] - 2026-07-03

### Fixed

- **Campus DNS Security label on metrics page** — the Site Statistics page still showed "DNS security filtering" as the card title; updated to match the rename in 1.6.2.

### Changed

- **Canonical URL consolidated** — `<link rel="canonical">` moved from individual page templates into `base.html`, using `site_url + request.path` automatically. Error pages (404, 500) suppress the tag via a block override. Any future page template gets the correct canonical for free.
- **Navbar simplified** — Site Statistics removed from the top navigation; it remains accessible via the footer. This also prepares for a potential future password-protection of that page without leaving a broken nav link.
- **Footer "Explore" trimmed** — reduced to three links (FAQ, About, Site Statistics), removing Speed Test and Connectivity which are already prominent in the navbar.

### Added

- **IndexNow ping script** — `scripts/indexnow_ping.py` reads the `indexnow_key` from `data/config.toml` and `SERVER_URL` from `.env`, then POSTs all public pages to Bing IndexNow. Run manually from the repo root after confirming a production deployment is live. Refuses to run if `SERVER_URL` points to localhost.

## [1.6.2] - 2026-07-03

### Fixed

- **IP protocol label pill** — the `IPv4`/`IPv6` badge inside the address copy card was restyled to match the card's color scheme: dark semi-transparent background (`rgba(0,0,0,0.35)`) with white text, consistent with the IP address and copy icon. Removed `text-transform: uppercase` so the label reads `IPv4`/`IPv6` matching the Campus Connectivity and Address Details cards. Empty state (during page load before the label is populated) no longer shows a visible placeholder chip.
- **Campus Connectivity card spacing** — the Campus DNS Security and Internet DNS Provider rows now sit flush against the connectivity test rows, visually reading as a single unified table. Previously a 1rem Bootstrap table margin and extra top margin created a noticeable gap between the two sections.

### Changed

- **"DNS Security Filtering" renamed to "Campus DNS Security"** — the label in the Campus Connectivity card, the downloadable support report, and the FAQ question have all been updated to clarify that this is a campus-specific protection. The UNC knowledge base article link in the FAQ retains the official UNC service name.
- **Navbar and footer order** — FAQ moved before About in the navbar to surface the most commonly-needed informational page sooner. The footer "Explore" column reordered to match (Speed Test → Connectivity → FAQ → About → Site Statistics); Connectivity was also missing from the footer and has been added.

---

## [1.6.1] - 2026-07-03

### Fixed

- **Duplicate `<h1>` tags on all non-home pages** — the site title in the base template was an `<h1>`, causing every interior page to have two `<h1>` elements (the site title and the page heading). The base template now renders the site title as a `<p class="site-title">` styled to match; `home.html` overrides the block back to `<h1>` so the home page retains a single correct heading for SEO.
- **Leaflet map tile images missing alt text** — Leaflet generated tile `<img>` elements with `alt=""` (empty), which Bing Webmaster Tools flagged as missing. Added `alt: 'OpenStreetMap tile'` to the `L.tileLayer` options so Leaflet sets a descriptive alt on every tile natively.
- **WCAG 2.2 Level AA accessibility** — comprehensive review and remediation across all templates, CSS, and JavaScript against the W3C standard. Critical fixes: dynamic diagnostic results now use `aria-live="polite"` so screen readers announce connection status, DNS results, and connectivity test outcomes without manual navigation; the IP copy cards no longer suppress focus outlines (`:focus { outline: none }` removed); the download report control is now a native `<button disabled>` instead of an `<a aria-disabled>` so keyboard activation is correctly blocked while data loads. Major fixes: FAQ section label colors darkened in light mode (Bootstrap `text-warning`/`text-info`/`text-primary` at 0.75rem failed 4.5:1 on white) with matching dark-mode overrides; footer section headings changed from `<p>` to `<h2>` elements for heading navigation; redundant `aria-label` attributes removed from footer links where visible text already serves as the accessible name; 500 error page given a distinct `<title>`; skip navigation restructured so "Skip to main content" is the first focusable element in the page and the two skip landmarks have distinct names. Minor fixes: all dynamically-injected Font Awesome icons given `aria-hidden="true"` (decorative) or `role="img" aria-label` (content-carrying); `#copy-notification` aria-live region moved to HTML so screen readers register it at page load rather than first click; social media icon links padded to meet the 24×24 px minimum touch target (WCAG 2.5.8); all data tables given `<caption class="visually-hidden">` and `scope="row"` on header cells; Leaflet marker popup no longer auto-opens inside a `role="img"` container; theme toggle button moved after heading content in DOM so tab order matches visual left-to-right sequence; connectivity page status cells given `aria-live="polite"`.

### Changed

- **README updated** — architecture and detection flow sections now reflect the blueprint structure introduced in 1.5.0; gunicorn command corrected from `"whatismyip:app"` to `wsgi:application`; running tests section expanded to include the coverage invocation.
- **FAQ external services entry corrected** — the answer previously said "yes, in one case" but the browser contacts up to three external services (ip-api.com for DNS provider, ipify.org for internet IP, and the DNS security test domain). All three are now listed accurately.
- **`.gitignore` updated** — added `.ruff_cache/` and `.claude/`.

---

## [1.6.0] - 2026-07-02

### Added

- **Internet path detection** — the page now makes a client-side request to ipify.org to check what IPv4 address internet servers see for the visitor's connection. This is compared against the address the campus server detected. When they differ, a note is appended to the connection status message explaining the situation with context-aware wording: split-tunnel VPN (campus VPN address + internet exits directly), campus NAT (wireless and other networks that use a different public IP for internet-bound traffic), or a generic split-path message when network purpose data is not available. The detected internet address is also included in the downloadable support report under the Connectivity section. A FAQ entry explains why the tool contacts an external service.

---

## [1.5.0] - 2026-07-02

### Changed

- **Wireless connection path diagram now includes the wireless controller** — the controller IP (`switchIP` from NAC) is shown as the final node in the connection path for all wireless connections. For named AP connections where a building is resolved, the order is Device → AP → Building → Controller. For Meraki-style connections where no building is available, the order is Device → AP → Controller. The controller is rendered with a server icon to distinguish it from campus access switches.
- **Application refactored to Flask application factory pattern** — `__init__.py` replaced with a `create_app()` factory; routes split into four blueprints (`main`, `api`, `pages`, `metrics`). Enables proper test isolation and is required for gunicorn multi-worker deployments.
- **Star imports removed** — all `from module import *` replaced with explicit named imports throughout.
- **Utility return type consistency** — `get_network`, `get_address_objects`, `get_ip_location`, `get_nit_building`, and `get_nit_building_by_id` now return `None` instead of `{}` when no result is found. An empty dict is truthy in JavaScript (causing the frontend to treat absent data as present); `None` serializes to `null` and is correctly treated as absent. A side effect: IP location API timeouts now trigger the same fallback dict as other failures rather than silently returning empty data.
- **Ruff lint rules expanded** — isort (`I`), pyupgrade (`UP`), and warnings (`W`) rule sets enabled. Import ordering enforced; `logger.warn()` corrected to `logger.warning()` (deprecated alias); percent-format logger calls converted to f-strings; Python 3.10+ union type syntax adopted throughout.
- **Dead code removed** — commented-out `getWhoIs` block and the unused `get_forwarded_address` function deleted from `utils.py`.
- **Type annotations added** to all public functions across `utils.py`, `db.py`, `site_config.py`, and all route modules.

### Added

- **Test suite expanded to 41 tests** — new test modules cover `db.py` (metrics store, event logging, dashboard queries), `pages.py` (static pages, redirects, error handlers, IndexNow key serving), and `site_config.py` (valid config, invalid CIDR skipping, unknown map provider fallback, missing/broken TOML). SQLite tests use `tmp_path` fixtures for isolation from the production PVC mount.

---

## [1.4.2] - 2026-07-01

### Fixed

- **NAC lookup order corrected to MAC-first** — `get_nac_info` now attempts `getEndSystemByMac` before `getEndSystemByIp` when IPAM returned a MAC address in the address object lookup. XMC operates primarily on MAC addresses; IP-to-session mappings are populated by supplemental data feeds and can lag behind the current session. The previous IP-first order caused unnecessary misses for devices whose NAC session record had not yet been updated with the current IP. IP lookup is now the fallback for addresses where IPAM has no active DHCP lease (static IPs, expired leases, most IPv6 addresses).
- **MAC address case normalization for XMC queries** — IPAM returns MAC addresses in lowercase (e.g. `22:b3:c6:57:7e:60`) but XMC's GraphQL API expects uppercase hex. The MAC is now converted to uppercase before being passed to `getEndSystemByMac`, preventing silent lookup failures for DHCP-leased addresses.
- **NAC IP fallback not triggering on XMC errors** — `getEndSystemByMac` returns `False` on an API/network error and `None` when the record is simply not found. The fallback condition was checking `is None`, so an XMC error would suppress the IP fallback entirely. Changed to `if not end_system_data` to catch both cases.
- **`NameError` in `get_nac_info` when IPAM provides no MAC** — `end_system_data` was only assigned inside the `if mac:` block, causing a `NameError` on the subsequent fallback check for addresses with no IPAM MAC. Initialized to `None` before the block.
- **Meraki wireless connections misidentified as wired** — `switchPortId` values in `MAC:SSID` format (e.g. `CC-6E-2A-D6-2E-40:eduroam`) were not matched by the existing wireless regex, which expects a named AP prefix (`AP-NAME (MAC):SSID`). A second pattern now detects the MAC-only format and correctly sets `connection_type` to `wireless`. Building lookup is not available for this format without a Meraki API call (noted for a future enhancement).
- **OpenShift S2I build failure** — adding `setup.cfg` for pytest-cov configuration caused OpenShift's Source-to-Image builder to treat the project as an installable Python package and fail with "Neither setup.py nor pyproject.toml found." Moved coverage configuration to `.coveragerc`, which S2I ignores.
- **Pipeline `tag_release` job never ran on production merges** — the branch condition was hardcoded to `"main"` but the production branch is `master`. Corrected to `"master"` so the job now appears and runs on merges to the production branch.

### Added

- **NAC miss warning log** — when a campus IP address exhausts both the MAC and IP lookups in XMC without finding an end system record, a `WARNING` is now emitted to the application log including the IP and MAC (if available). Aids diagnosis of devices that appear on campus but have no NAC session.

---

## [1.4.1] - 2026-07-01

### Added

- **Ruff linter** — `ruff.toml` configured with appropriate ignores; `ruff_lint` job added to the CI lint stage alongside black.
- **Bandit security scan** — `security_scan_bandit` CI job checks for code-level security issues at medium severity/confidence. `extreme.py` is excluded (legacy CLI tool with its own patterns).
- **Test coverage reporting** — `pytest-cov` added to the test job with a 50% floor measured against `__init__.py`. `extreme.py` and `utils.py` are excluded from measurement as they require live external infrastructure. Coverage config lives in `setup.cfg`.
- **Pip dependency caching** — shared pip cache across CI jobs keyed on `requirements.txt`, reducing install time on repeated pipeline runs.
- **Automated release tagging** — `tag_release` CI job runs on `main`, extracts the version from `__init__.py`, and pushes an annotated git tag if one does not already exist.

### Changed

- **`pip-audit` now blocks the pipeline** — removed `allow_failure: true`; CVE findings in dependencies will fail the build.

### Fixed

- Two format string bugs in `extreme.py` — `"ERROR: get MAC '' failed '%s'"` was missing the MAC address argument; corrected to `"ERROR: get MAC '%s' failed '%s'"`.
- Removed unused `proxy_address` and `proxy_detected` variable assignments from `utils.py`.
- Bare `except:` clause in `extreme.py` tightened to `except Exception:`.
- Duplicate `import ipaddress` removed from `__init__.py`; import consolidated at the top of the file.

---

## [1.4.0] - 2026-07-01

### Added

- **Clock sync check** — the Your Device card includes a Clock row showing whether the device's system clock is synchronized with the server. Offsets under 30 seconds show a green "Synchronized" status; 30 seconds to 5 minutes show a warning with the measured offset; over 5 minutes show an error noting potential authentication and VPN failures.
- **Connectivity Tests page** (`/connectivity`) — a new page runs client-side reachability tests against a configurable list of campus and internet targets. Tests run automatically on page load and can be re-run on demand. Each target shows live status (reachable with latency, timed out, or unreachable). Targets are configured via `[[connectivity.targets]]` entries in `data/config.toml`. A footnote explains that results use browser fetch in `no-cors` mode and reflect the visitor's network path, not the server's.

### Changed

- **Connectivity nav link added** between Speed Test and About in the main navigation.
- **Collapsible navbar on small screens** — the main navigation now collapses below 768 px into a hamburger toggle. A vanilla JS handler wires up the toggle on all pages (MDB JS is only loaded on the home page). The active-page indicator switches from a bottom border to a left border when the menu is open vertically.
- **IP address font scales with viewport** — the hero IP bars use `font-size: clamp(1.1rem, 4.5vw, 2.6rem)` so the size shrinks smoothly on narrow screens rather than snapping at a fixed breakpoint. `<wbr>` break hints are inserted after each `.` and `:` separator so the browser wraps at segment boundaries rather than mid-digit.

### Fixed

- **Connectivity page horizontal scroll on mobile** — the card header used `flex-shrink-0` on the target name, preventing it from shrinking. Long names such as "Undergraduate Library" combined with a `text-nowrap` status badge forced cards wider than the viewport, causing a page-level horizontal scroll that clipped the footnote and footer. Removing `flex-shrink-0` allows long names to wrap within the card instead.

---

## [1.3.0] - 2026-06-30

### Added

- **Error state for failed API calls** — if the primary connection lookup fails (network error or server error), the status row updates to a warning message with a "Refresh to try again" link instead of remaining stuck on "Testing connection…". The Report button stays disabled until a successful response is received.
- **Campus address not in IPAM notice** — when a visitor is identified as on-campus but the IP address is not found in IPAM, an inline note appears in the address detail card where the network and VLAN rows would otherwise be, rather than leaving those rows silently absent.
- **Consistent page heading pattern** — FAQ, About, Speed Test, and Site Statistics pages now open with a carolina blue `<h1>` heading and a muted subtitle, replacing the previous card-wrapped intro sections and eliminating title redundancy with the active navbar link.
- **Site Statistics dashboard redesign** — stat cards now display carolina blue numbers with on-campus and off-campus percentage captions; the static "Reporting period" card is replaced by a computed daily average. Three section labels (Traffic, Visitors, Network) with dividers group the charts and tables. Font Awesome icons added to all card titles for consistency with the rest of the site.

### Changed

- **Dark navy navbar and footer** — the navbar and footer now use a dark navy background (`--unc-navy` in light mode, `--unc-bolin-creek` for dark mode contrast) via CSS custom properties (`--site-chrome`, `--site-chrome-text`, `--site-chrome-link`). Navbar links are uppercase with letter-spacing, matching the ITS website style; hover color is Carolina Blue. Footer links use a lighter tint for legibility on the dark background.
- **Full-width navbar** — the navbar color now extends edge-to-edge, matching the ITS website layout. The link container remains constrained to the page width.
- **Compressed page title area** — vertical padding reduced and logo scaled down to match ITS website spacing conventions. Italic style removed from the site title. Tagline "Network diagnostics · UNC Information Technology Services" added below the title.
- **IP address bars redesigned as a hero element** — carolina blue tonal gradient background, larger IP text (2.6 rem, 700 weight), and elevated box shadow. IP version labels restored to the left side to keep the bars compact.
- **Loading animation on second IP bar** — a skeleton pulse plays while the second address is being detected, replaced by the result when it arrives.
- **Report button relocated** — moved from the navbar to the status row on the home page, right-justified alongside the connection status message. Keeps the navbar uncluttered and keeps the button adjacent to the data it exports.
- **Home page intro paragraph removed** — the three-sentence lead-in paragraph is removed. SEO coverage is maintained through the existing meta description, keywords, and JSON-LD structured data.
- **Section divider** added between the address bars and the card row on the home page.
- **Site Statistics:** "DNS provider" card renamed to "Internet DNS provider" for consistency with home page terminology.

### Fixed

- Footer social icons were invisible on the dark navy footer in both themes because a hardcoded inline `color` value overrode the CSS custom property. Removed the inline style so icons correctly inherit `--site-chrome-link`.
- FAQ and About pages had a double-nested `<div class="container">` wrapper; the base template already provides the container. Removed the redundant wrapper.
- Site Statistics last card row had no bottom margin, causing content to touch the footer. Added `mb-4` to the final row.
- Open Source card on the About page now uses the subtle tinted background (`--site-subtle-bg`) to match the visual treatment of the bottom card on the home page.
- Static asset cache busting: all CSS and JS `url_for` references across every template now append `?v={{ app_version }}` so browser caches are invalidated automatically on each version bump, preventing stale styles or scripts after a deploy.
- Mixed-network address detection: when a device's IPv4 and IPv6 addresses resolve to different networks (e.g., campus IPv4 with iCloud Private Relay routing IPv6 off-campus), a supplementary note is appended to the connection status message. Detects iCloud Private Relay by ISP name, VPN/proxy by the ip-api proxy flag, and falls back to a generic split-network message for other cases.

---

## [1.2.0] - 2026-06-30

### Added

- **NAC connection path diagram** displayed by default between the address bars and the More Details section. For wired connections the diagram shows: Your Device → Switch Port → Switch IP → Building. For wireless connections: Your Device → Access Point (with SSID) → Building. Nodes are rendered as circular icon badges connected by solid (wired) or dashed (wireless) lines.
- Connection path diagram adapts to screen size: vertical stacked layout on mobile (icon left, label right, short vertical connector), horizontal layout on larger screens.
- More Details button relocated from the connectivity card into the connection path row, right-justified and bottom-aligned, so it remains adjacent to the section it expands.

### Changed

- ISP and Org rows reordered in the address detail cards so Org appears immediately below ISP (both describe the same network entity).
- City and Region rows consolidated into a single **Location** row displayed as "City, State" — saves one row of vertical space. Falls back gracefully if only one value is returned by the location API.
- Detail cards (network config, building, device) now expand to the full page width rather than being capped at 560 px.

### Fixed

- More Details button was hidden for visitors without NAC data because the button moved inside the connection path row (`#nac-diagram-row`) which was only shown when NAC end system data was present. Fixed so any data that populates the expanded section also reveals the row and button.

---

## [1.1.0] - 2026-06-29

### Added

- Support report download: a **Report** button in the navigation bar (home page only) generates a self-contained, print-ready HTML page containing the user's IP addresses, connection status, campus network details, NAC information, network configuration, DNS results, and device details. The button is disabled until connection data has loaded, then activates automatically. Clicking it opens a new window from which the user can Save as PDF via the browser's Print dialog and attach the file to a help ticket.
- FAQ entry explaining how to use the Report feature, including keyboard shortcuts and popup blocker guidance.
- DNS metrics: client-side DNS test results are now reported back to the server for aggregate tracking. DNS provider (geo and IP from ip-api.com) and DNS security filtering status (active/inactive/inconclusive) are recorded as separate `dns_result` events so neither depends on the other's timing. The metrics database schema gains `dns_filtering`, `dns_ip`, `dns_geo`, `edns_ip`, and `edns_geo` columns with backward-compatible migrations.
- Site Statistics page gains two new charts: **DNS security filtering** doughnut (active/inactive/unable to verify split, with summary count table) and **DNS provider** breakdown table (top providers by geo label).
- All doughnut charts on the Site Statistics page now include a summary table beneath them showing exact counts and percentages.
- Protocol version chart changed from a doughnut to a vertical bar chart for better use of space and readability when only one or two protocols are present.
- Protocol version bar chart summary table removed; the y-axis and x-axis labels already convey the same information.

### Fixed

- Duplicate log lines in production: Flask's logger was propagating to Python's root logger, which gunicorn also captures, causing every `app.logger` call to appear twice. Fixed by setting `app.logger.propagate = False`.
- Reverse DNS lookup failures downgraded from WARNING to DEBUG; PTR records are absent for the majority of ISP and IPv6 addresses, making this a normal condition rather than an actionable warning.
- On-campus IPs with no matching network in IPAM now log at ERROR level with a distinct message (`has no matching network in IPAM`) rather than being silently folded into the no-Purpose warning.
- On-campus IPs found in IPAM but missing a Purpose extattr continue to log at WARNING, now clearly separated from the no-match case above.

---

## [1.0.2] - 2026-06-29

### Changed

- Header logo replaced with a new flat-style AI-generated illustration with a clean transparent background; favicon and web app manifest icon set regenerated from the new source
- Map card visible on initial page load with a subtle placeholder background instead of appearing after AJAX returns, eliminating horizontal layout shift of the address bar column (CLS improvement)
- Connection status line pre-populated with "Testing connection…" spinner on initial render instead of being empty, reserving space before the real status is written (CLS improvement)
- Leaflet map marker stamped with the location name as `alt` text; map container given `role="img"` and `aria-label` for screen readers

---

## [1.0.1] - 2026-06-28

### Added

- `?simulate=1` URL parameter returns anonymized RFC 5737 / RFC 3849 demo data (`192.0.2.50`, `2001:db8::50`) for both IPv4 and IPv6 hostinfo calls — useful for screenshots and local UI development without campus network access
- Screenshot added to `docs/` and displayed in README

### Changed

- Header logo replaced with a new flat-style illustration; favicon and web app manifest icon set regenerated from the new source; old favicon files removed from `static/img/`

### Fixed

- Dark mode: FAQ accordion items now inherit `--site-surface` / `--site-text` theme variables; collapsed chevron icon inverted for visibility
- Dark mode: Leaflet map tile pane rendered with CSS `invert` + `hue-rotate` filter so the map tracks the theme toggle automatically
- Dark mode: Metrics doughnut charts — replaced `#2C5080` (matches dark card surface, invisible) with lighter alternatives; added 2 px segment borders using the card surface color so adjacent slices remain distinct

---

## [1.0.0] - 2026-06-28

### Added

- Site-wide navigation bar (Home, Speed Test, About, FAQ, Site Statistics) with active-page highlighting and dark mode support
- Dedicated Speed Test page (`/speedtest`) with the Ookla Speedtest Custom iframe; home page links to it rather than embedding it inline
- FAQ page with accordion format, color-coded question groups, Font Awesome icons, and JSON-LD structured data
- Organization breakdown card on the metrics dashboard alongside ISP and country breakdowns
- UNC utility bar served locally (HTML + CSS) — eliminates the deferred external script that was causing a flash of unstyled content on page load
- HTTP caching: `Cache-Control: public, max-age=300` on HTML pages; `max-age=86400` on static assets; 5-minute in-memory TTL on the metrics SQLite queries
- `alt=""` stamped on Leaflet-generated map tile and marker images via MutationObserver (fixes Bing Webmaster Tools SEO notice)
- Application version (`1.0.0`) defined in `__init__.py`, injected into all templates, and displayed in the footer
- `data/config.toml.example` committed to the repository for easier onboarding
- `SECURITY.md` with responsible disclosure instructions
- `CONTRIBUTING.md` with development setup and contribution guidelines

### Changed

- Metrics page terminology: "lookups" → "visits", "Usage Metrics" → "Site Statistics" throughout UI, meta tags, and JSON-LD
- About and FAQ pages restyled: content pulled out of cards to match the site's wider layout; accordion replaces flat list on FAQ
- Page headings removed from About, FAQ, and Metrics pages (redundant with the navbar active state)
- Speedtest Server external link removed from footer
- Footer copyright line now includes the application version number
- IPv6 address overflow fixed on mobile using `overflow-wrap: anywhere` and `min-width: 0` on flex children
- `display-7` Bootstrap class (non-existent) removed from address headings on home page
- Navbar uses `flex-wrap: wrap` so links reflow gracefully on very narrow screens

### Fixed

- `data/` gitignore pattern changed from `data/` to `data/*` so the `!data/config.toml.example` negation rule takes effect correctly

---

## [0.x] - 2022-03-23 through 2026-06-27

Four years of active development and production use at UNC Chapel Hill ITS. This period covers the initial build, dual-stack IPv4/IPv6 detection, Infoblox IPAM integration, Extreme Networks NAC integration, geolocation, DNS security filtering, the metrics dashboard, dark mode, map support, and numerous refinements based on real-world use.

The full history of contributions during this period is available in the git log.
