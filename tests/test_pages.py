"""Tests for pages blueprint — static pages, redirects, file serving, error handlers."""

import html
import json
import re
import xml.etree.ElementTree as ET
from ipaddress import ip_network

import pytest

from whatismyip import create_app


@pytest.fixture
def app(tmp_path):
    db = tmp_path / "metrics.sqlite3"
    return create_app({"TESTING": True, "METRICS_DB_PATH": str(db)})


@pytest.fixture
def client(app):
    with app.test_client() as c:
        yield c


def _structured_data(response):
    blocks = re.findall(
        rb'<script type="application/ld\+json">\s*(.*?)\s*</script>',
        response.data,
        re.DOTALL,
    )
    return [json.loads(block) for block in blocks]


# --- Trailing-slash redirects ---


@pytest.mark.parametrize(
    ("path", "location"),
    [
        ("/about/", "/about"),
        ("/faq/", "/faq"),
        ("/speedtest/", "/speedtest"),
        ("/connectivity/", "/connectivity"),
        ("/dns-lookup/", "/dns-lookup"),
    ],
)
def test_trailing_slash_redirects(client, path, location):
    response = client.get(path)
    assert response.status_code == 308
    assert response.headers["Location"] == location


# --- Page content ---


@pytest.mark.parametrize(
    ("address", "rendered"),
    [
        ("192.0.2.10", "192.<wbr>0.<wbr>2.<wbr>10"),
        ("2001:db8::10", "2001:<wbr>db8:<wbr>:<wbr>10"),
        ("<svg/onload=alert`1`>", "&lt;svg/onload=alert`1`&gt;"),
    ],
)
def test_home_address_escapes_headers_and_preserves_line_breaks(
    client, monkeypatch, address, rendered
):
    for name in ("CLIENT_ADDRESS", "CLIENT_ADDRESS_V4", "FORWARDED_FOR"):
        monkeypatch.delenv(name, raising=False)
    response = client.get("/", headers={"X-Forwarded-For": address})
    assert response.status_code == 200
    assert f'class="ip-hero-text mb-0">{rendered}</h2>'.encode() in response.data


def test_connectivity_page_renders(client):
    response = client.get("/connectivity")
    assert response.status_code == 200
    assert b"Run browser-based connectivity tests" in response.data
    assert (
        b'<meta name="keywords" content="connectivity test, network diagnostics'
        in response.data
    )
    structured_data = _structured_data(response)
    assert structured_data[0]["@type"] == "WebApplication"
    assert structured_data[0]["name"] == "UNC Connectivity Tests"
    assert structured_data[0]["url"].endswith("/connectivity")


def test_speedtest_page_renders(client):
    response = client.get("/speedtest")
    assert response.status_code == 200
    assert (
        b'<meta name="keywords" content="internet speed test, network speed test'
        in response.data
    )
    structured_data = _structured_data(response)
    assert structured_data[0]["@type"] == "WebPage"
    assert structured_data[0]["mainEntity"]["@type"] == "WebApplication"
    assert structured_data[0]["mainEntity"]["provider"]["name"] == "Ookla"


def test_dns_lookup_page_renders_when_enabled(app, client):
    app.config["DNS_LOOKUP_ENABLED"] = True
    response = client.get("/dns-lookup")
    assert response.status_code == 200
    assert b"<title>DNS Lookup Tool" in response.data
    assert b"Look up A, AAAA, CNAME, MX, TXT, NS, SOA, and PTR records" in response.data
    assert (
        b'<meta name="keywords" content="DNS lookup, DNS record lookup' in response.data
    )
    assert b"Answer comparison" in response.data
    assert b"What this DNS lookup tool checks" in response.data
    assert b'id="dns-about"' in response.data
    assert b"Supported DNS record types" in response.data
    assert b"Campus and public DNS comparison" in response.data
    assert b'"@type": "WebApplication"' in response.data
    assert b'"name": "UNC DNS Lookup Tool"' in response.data
    assert b"dns-select-icon" in response.data
    assert b'id="dns-share"' in response.data
    assert b"Copy query link" in response.data
    assert b"Copy results as text" in response.data
    assert b"Copy result image" in response.data
    assert b"Download PNG" in response.data
    assert b"ClipboardItem" in response.data
    assert b"createResultCanvas" in response.data
    assert b"dnsAbout.hidden = true" in response.data
    assert b"dnsAbout.hidden = false" in response.data
    assert b"URLSearchParams" in response.data
    assert b"DNS Lookup" in response.data


@pytest.mark.parametrize(
    ("path", "keywords"),
    [
        ("/faq", b"IP address FAQ, campus network help"),
        ("/about", b"UNC IP address tool, UNC network diagnostics"),
    ],
)
def test_informational_pages_use_specific_meta_keywords(client, path, keywords):
    response = client.get(path)
    assert response.status_code == 200
    assert b'<meta name="keywords" content="' + keywords in response.data


def test_faq_documents_hostinfo_rate_limit(client):
    response = client.get("/faq")

    assert response.status_code == 200
    assert b"The endpoint is rate-limited" in response.data
    assert b"Retry-After" in response.data
    assert b"HTTP <code>429</code>" in response.data

    faq_data = next(
        block for block in _structured_data(response) if block["@type"] == "FAQPage"
    )
    api_question = next(
        question
        for question in faq_data["mainEntity"]
        if question["name"] == "Is an API available?"
    )
    assert "Retry-After" in api_question["acceptedAnswer"]["text"]


def test_pages_include_social_image_alt_text(client):
    response = client.get("/about")
    assert response.status_code == 200
    expected = b"What Is My IP? logo: a laptop with a question mark"
    assert b'<meta property="og:image:alt" content="' + expected in response.data
    assert b'<meta name="twitter:image:alt" content="' + expected in response.data


def test_hostinfo_script_handles_rate_limit_retries(client):
    response = client.get("/static/js/whatismyip.js")

    assert response.status_code == 200
    assert b"HOSTINFO_MAX_AUTO_RETRIES = 2" in response.data
    assert b"getResponseHeader('Retry-After')" in response.data
    assert b"Too many refreshes. Retrying connection details" in response.data
    assert b"options.xhr.status !== 429" in response.data


def test_dns_lookup_page_returns_404_when_disabled(app, client):
    app.config["DNS_LOOKUP_ENABLED"] = False
    assert client.get("/dns-lookup").status_code == 404


def test_dns_lookup_page_can_be_restricted_to_campus(app, client, monkeypatch):
    app.config["DNS_LOOKUP_ENABLED"] = True
    app.config["DNS_LOOKUP_PAGE_CAMPUS_ONLY"] = True
    monkeypatch.setattr("whatismyip.routes.pages.is_campus_ip", lambda address: False)
    assert client.get("/dns-lookup").status_code == 403


# --- Static file serving ---


def test_robots_txt_is_served(client):
    response = client.get("/robots.txt")
    assert response.status_code == 200


def test_sitemap_xml_is_served(client):
    response = client.get("/sitemap.xml")
    assert response.status_code == 200


# --- IndexNow key file ---


def test_indexnow_key_returns_200_when_key_matches(app, client):
    app.config["INDEXNOW_KEY"] = "abc123"
    response = client.get("/abc123.txt")
    assert response.status_code == 200
    assert response.data == b"abc123"


def test_indexnow_key_returns_404_when_no_key_configured(client):
    response = client.get("/anything.txt")
    assert response.status_code == 404


def test_indexnow_key_returns_404_when_filename_does_not_match(app, client):
    app.config["INDEXNOW_KEY"] = "abc123"
    response = client.get("/wrongkey.txt")
    assert response.status_code == 404


# --- Error handlers ---


def test_404_handler_renders_template(client):
    response = client.get("/this-path-does-not-exist-at-all")
    assert response.status_code == 404
    assert b"404" in response.data
    assert b'<meta name="robots" content="noindex, nofollow">' in response.data
    assert b"The requested page could not be found" in response.data
    assert b'<link rel="canonical"' not in response.data


def test_500_handler_renders_template(client):
    response = client.get("/trigger-500")
    assert response.status_code == 500
    assert b"500" in response.data
    assert b'<meta name="robots" content="noindex, nofollow">' in response.data
    assert b"encountered an internal server error" in response.data
    assert b'<link rel="canonical"' not in response.data


@pytest.mark.parametrize("enabled", [False, True])
def test_certificate_faq_matches_visible_content_and_feature_flag(app, client, enabled):
    app.config["TLS_DIAGNOSTICS_ENABLED"] = enabled
    response = client.get("/faq")
    assert response.status_code == 200
    faq = next(
        block for block in _structured_data(response) if block["@type"] == "FAQPage"
    )
    markup = response.data.decode()
    titles = [
        html.unescape(title.strip())
        for title in re.findall(
            r'<h3 class="accordion-header" id="faq-tls-[a-z]+-heading">.*?</i>\s*(.*?)\s*</button>',
            markup,
            re.DOTALL,
        )
    ]
    questions = {
        entry["name"]: entry["acceptedAnswer"]["text"] for entry in faq["mainEntity"]
    }
    assert len(titles) == (3 if enabled else 0)
    expected = {
        "Who can use TLS Certificate Diagnostics?",
        "What does the certificate report show?",
        "Does a valid trust path guarantee that a browser will accept the site?",
    }
    assert set(titles) == (expected if enabled else set())
    assert expected.intersection(questions) == (expected if enabled else set())
    bodies = re.findall(
        r'<div id="faq-tls-[a-z]+" class="accordion-collapse collapse"[^>]*>\s*<div class="accordion-body">(.*?)</div>',
        markup,
        re.DOTALL,
    )
    for title, body in zip(titles, bodies, strict=True):
        paragraphs = re.findall(r"<p[^>]*>(.*?)</p>", body, re.DOTALL)
        answer = " ".join(
            html.unescape(paragraph.strip())
            for paragraph in paragraphs
            if "<a " not in paragraph
        )
        assert questions[title] == answer
    assert (
        '<a href="/tls-diagnostics">Open TLS Certificate Diagnostics</a>' in markup
    ) is enabled
    assert (
        '<h2 class="faq-section-label text-primary">Certificates</h2>' in markup
    ) is enabled


@pytest.mark.parametrize("dns_enabled", [False, True])
@pytest.mark.parametrize("tls_enabled", [False, True])
def test_faq_feature_sections_and_structured_answers(
    app, client, dns_enabled, tls_enabled
):
    app.config.update(
        DNS_LOOKUP_ENABLED=dns_enabled, TLS_DIAGNOSTICS_ENABLED=tls_enabled
    )
    response = client.get("/faq")
    assert response.status_code == 200
    markup = response.data.decode()
    data = next(
        item for item in _structured_data(response) if item["@type"] == "FAQPage"
    )
    structured = {
        entry["name"]: entry["acceptedAnswer"]["text"] for entry in data["mainEntity"]
    }
    headers = {
        identifier: html.unescape(title.strip())
        for identifier, title in re.findall(
            r'<h3 class="accordion-header" id="(faq-[a-z-]+)-heading">.*?</i>\s*(.*?)\s*</button>',
            markup,
            re.DOTALL,
        )
    }
    bodies = dict(
        re.findall(
            r'<div id="(faq-[a-z-]+)" class="accordion-collapse collapse"[^>]*>\s*<div class="accordion-body">(.*?)</div>',
            markup,
            re.DOTALL,
        )
    )
    identifiers = [
        "faq-connectivity-test",
        "faq-connectivity-result",
        "faq-speed-compare",
        "faq-isp-org",
        "faq-privacy",
        "faq-external-service",
    ]
    dns_ids = [
        "faq-lookup-compare",
        "faq-lookup-difference",
        "faq-lookup-records",
        "faq-lookup-sharing",
    ]
    assert set(dns_ids).intersection(headers) == (
        set(dns_ids) if dns_enabled else set()
    )
    if dns_enabled:
        identifiers += dns_ids
    for identifier in identifiers:
        paragraphs = re.findall(
            r"<(?:p|li)[^>]*>(.*?)</(?:p|li)>", bodies[identifier], re.DOTALL
        )
        visible_answer = " ".join(
            html.unescape(re.sub(r"<[^>]+>", "", paragraph)).strip()
            for paragraph in paragraphs
            if "<a " not in paragraph
        )
        assert structured[headers[identifier]] == visible_answer
    assert ("faq-tls-access" in headers) is tls_enabled
    # Moved answers retain one heading and one collapse target.
    ids = re.findall(r'id="(faq-[a-z-]+)"', markup)
    assert len(ids) == len(set(ids))
    assert ids.count("faq-speedtest-heading") == 1
    assert ids.count("faq-isp-org-heading") == 1
    assert "faq-stats-counts" not in ids
    assert not any("site statistics" in name.lower() for name in structured)
    main = re.search(r"<main\b.*?</main>", markup, re.DOTALL).group()
    assert 'href="/metrics"' not in main
    assert (
        "Application and webserver logs can contain request IP addresses"
        in structured["Is my IP address being stored or tracked?"]
    )


@pytest.mark.parametrize("dns_enabled", [False, True])
@pytest.mark.parametrize("dns_campus_only", [False, True])
@pytest.mark.parametrize("tls_enabled", [False, True])
def test_sitemap_lists_public_enabled_pages_and_content_dates(
    app, client, dns_enabled, dns_campus_only, tls_enabled
):
    base = "https://diagnostics.example.edu"
    app.config.update(
        SERVER_URL=base + "/",
        DNS_LOOKUP_ENABLED=dns_enabled,
        DNS_LOOKUP_PAGE_CAMPUS_ONLY=dns_campus_only,
        TLS_DIAGNOSTICS_ENABLED=tls_enabled,
    )
    response = client.get("/sitemap.xml", headers={"Host": "untrusted.example"})
    assert response.status_code == 200
    assert response.mimetype == "application/xml"
    assert response.cache_control.public
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    root = ET.fromstring(response.data)
    entries = {
        node.find("s:loc", ns).text: node.find("s:lastmod", ns).text
        for node in root.findall("s:url", ns)
    }
    expected = {"/", "/speedtest", "/connectivity", "/faq", "/about"}
    if dns_enabled and not dns_campus_only:
        expected.add("/dns-lookup")
    if tls_enabled:
        expected.add("/tls-diagnostics")
    assert set(entries) == {base + path for path in expected}
    assert entries[base + "/"] == "2026-11-06"
    assert entries[base + "/faq"] == "2026-12-08"
    for path, date in (
        ("/tls-diagnostics", "2026-12-11"),
        ("/dns-lookup", "2026-12-08"),
    ):
        if base + path in entries:
            assert entries[base + path] == date
    assert entries[base + "/about"] == "2026-10-16"
    assert not any("/metrics" in url or "/api/" in url for url in entries)


def test_robots_uses_configured_sitemap_url(app, client):
    app.config["SERVER_URL"] = "https://diagnostics.example.edu/"
    response = client.get("/robots.txt", headers={"Host": "untrusted.example"})
    assert response.status_code == 200
    assert response.mimetype == "text/plain"
    assert response.cache_control.public
    assert response.data.decode().splitlines() == [
        "User-agent: *",
        "Disallow:",
        "Sitemap: https://diagnostics.example.edu/sitemap.xml",
    ]


@pytest.mark.parametrize("campus", [False, True])
def test_certificate_search_metadata_is_public_and_controls_stay_campus_only(
    app, client, campus
):
    base = "https://diagnostics.example.edu"
    institution = 'Example University </script><script>alert("test")</script>'
    app.config.update(
        SERVER_URL=base + "/",
        SITE_NAME=institution,
        TLS_DIAGNOSTICS_ENABLED=True,
        CAMPUS_NETWORKS=[ip_network("192.0.2.0/24")],
    )
    response = client.get(
        "/tls-diagnostics?hostname=private.example",
        environ_overrides={"REMOTE_ADDR": "192.0.2.10" if campus else "198.51.100.10"},
    )
    assert response.status_code == 200
    markup = response.data.decode()
    canonical = base + "/tls-diagnostics"
    assert f'<link rel="canonical" href="{canonical}">' in markup
    assert f'<meta property="og:url" content="{canonical}">' in markup
    assert '<meta name="robots" content="index, follow">' in markup
    title = re.search(r"<title>(.*?)</title>", markup).group(1)
    assert f'<meta property="og:title" content="{title}">' in markup
    assert f'<meta name="twitter:title" content="{title}">' in markup
    schema = _structured_data(response)[0]
    assert schema["@type"] == "WebApplication"
    assert schema["url"] == canonical
    assert schema["provider"]["name"] == institution
    assert schema["provider"]["url"] == base
    assert schema["audience"]["audienceType"] == "Campus and campus VPN users"
    assert "Example University </script>" not in markup
    assert "private.example" not in markup
    assert "TLS/SSL certificate checker" in markup
    assert ('id="tls-form"' in markup) is campus
    assert ('id="tls-share-toggle"' in markup) is campus
    assert ('aria-controls="tls-share-options"' in markup) is campus
    assert ("/static/js/tls-diagnostics.js" in markup) is campus
    assert response.cache_control.private and response.cache_control.no_store
