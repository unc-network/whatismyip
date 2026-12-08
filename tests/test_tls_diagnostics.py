"""Campus access, certificate-policy, and socket-boundary regression tests."""

import errno
import ipaddress
import sqlite3
import ssl
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from whatismyip import create_app
from whatismyip.routes.tls import DiagnosticLimiter
from whatismyip.tls_diagnostics import (
    DiagnosticError,
    RestrictedDestination,
    _socket_chain,
    analyze_chain,
    certificate_details,
    inspect_certificate,
    normalize_target,
    observe_tls,
    resolve_target,
)


def _certificate(
    subject,
    key,
    issuer,
    issuer_key,
    *,
    ca=False,
    expired=False,
    hostname=None,
    not_after=None,
):
    now = datetime.now(UTC)
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=30))
        .not_valid_after(not_after or now + timedelta(days=-1 if expired else 30))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()),
            critical=False,
        )
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=ca,
                crl_sign=ca,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
    )
    if not ca:
        builder = builder.add_extension(
            x509.SubjectAlternativeName([x509.DNSName(hostname or "www.example.org")]),
            critical=False,
        ).add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
    return builder.sign(issuer_key, hashes.SHA256())


def _name(value):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, value)])


def _der(cert):
    return cert.public_bytes(serialization.Encoding.DER)


@pytest.fixture
def pki(tmp_path):
    root_key, intermediate_key, leaf_key = [
        ec.generate_private_key(ec.SECP256R1()) for _ in range(3)
    ]
    root_name, intermediate_name = _name("Test Root"), _name("Test Intermediate")
    root = _certificate(root_name, root_key, root_name, root_key, ca=True)
    intermediate = _certificate(
        intermediate_name, intermediate_key, root_name, root_key, ca=True
    )
    leaf = _certificate(
        _name("www.example.org"), leaf_key, intermediate_name, intermediate_key
    )
    bundle = tmp_path / "roots.pem"
    bundle.write_bytes(root.public_bytes(serialization.Encoding.PEM))
    return SimpleNamespace(
        root=root,
        intermediate=intermediate,
        leaf=leaf,
        bundle=str(bundle),
        leaf_key=leaf_key,
        intermediate_key=intermediate_key,
        root_key=root_key,
    )


def test_valid_chain_has_separate_supplied_and_trusted_path(pki):
    result = analyze_chain(
        "www.example.org", [_der(pki.leaf), _der(pki.intermediate)], pki.bundle
    )
    assert result["validation"]["status"] == "valid"
    assert len(result["supplied_chain"]) == 2
    assert len(result["verified_path"]) == 3
    assert result["verified_path"][-1]["source"] == "trust_store"
    assert result["verified_path"][0]["sha256"] == result["supplied_chain"][0]["sha256"]
    assert result["hostname_match"] is True
    assert result["revocation"]["status"] == "not_checked"
    assert result["supplied_chain"][0]["public_key"].startswith("EC ")
    assert result["supplied_chain"][0]["public_key_algorithm"] == "EC"
    assert result["supplied_chain"][0]["public_key_curve"] == "secp256r1"
    assert result["supplied_chain"][0]["signature_hash"] == "sha256"


def test_missing_intermediate_is_reported_without_fetching(pki):
    result = analyze_chain("www.example.org", [_der(pki.leaf)], pki.bundle)
    assert result["validation"]["status"] == "invalid"
    assert result["verified_path"] == []
    assert any(
        "missing intermediate" in finding["message"].lower()
        for finding in result["findings"]
    )


def test_hostname_mismatch_fails_validation(pki):
    result = analyze_chain(
        "other.example.org", [_der(pki.leaf), _der(pki.intermediate)], pki.bundle
    )
    assert result["hostname_match"] is False
    assert result["validation"]["status"] == "invalid"


def test_expired_leaf_is_still_visible(pki):
    expired = _certificate(
        _name("www.example.org"),
        pki.leaf_key,
        pki.intermediate.subject,
        pki.intermediate_key,
        expired=True,
    )
    result = analyze_chain(
        "www.example.org", [_der(expired), _der(pki.intermediate)], pki.bundle
    )
    assert result["validation"]["status"] == "invalid"
    assert result["supplied_chain"][0]["validity"] == "expired"
    assert any("expired" in finding["message"] for finding in result["findings"])


def test_server_supplied_root_does_not_create_trust(pki, tmp_path):
    foreign_key = ec.generate_private_key(ec.SECP256R1())
    foreign = _certificate(
        _name("Foreign Root"), foreign_key, _name("Foreign Root"), foreign_key, ca=True
    )
    bundle = tmp_path / "foreign.pem"
    bundle.write_bytes(foreign.public_bytes(serialization.Encoding.PEM))
    result = analyze_chain(
        "www.example.org",
        [_der(pki.leaf), _der(pki.intermediate), _der(pki.root)],
        str(bundle),
    )
    assert result["validation"]["status"] == "invalid"
    assert result["verified_path"] == []


def test_cross_signed_intermediate_uses_the_trusted_alternative(pki, tmp_path):
    alternative_key = ec.generate_private_key(ec.SECP256R1())
    alternative = _certificate(
        _name("Alternative Root"),
        alternative_key,
        _name("Alternative Root"),
        alternative_key,
        ca=True,
    )
    cross_signed = _certificate(
        pki.intermediate.subject,
        pki.intermediate_key,
        alternative.subject,
        alternative_key,
        ca=True,
    )
    bundle = tmp_path / "alternative.pem"
    bundle.write_bytes(alternative.public_bytes(serialization.Encoding.PEM))
    result = analyze_chain(
        "www.example.org",
        [_der(pki.leaf), _der(pki.intermediate), _der(cross_signed)],
        str(bundle),
    )
    assert result["validation"]["status"] == "valid"
    assert len(result["supplied_chain"]) == 3
    assert (
        result["verified_path"][1]["sha256"]
        == cross_signed.fingerprint(hashes.SHA256()).hex()
    )
    assert result["verified_path"][-1]["label"] == "Alternative Root"
    assert not any(f.get("code") == "chain_order" for f in result["findings"])


def test_actual_tls_handshake_exposes_supplied_chain(pki, tmp_path):
    """Exercise CPython/OpenSSL rather than only a mocked chain getter."""
    cert_path, key_path = tmp_path / "server.pem", tmp_path / "server-key.pem"
    cert_path.write_bytes(
        pki.leaf.public_bytes(serialization.Encoding.PEM)
        + pki.intermediate.public_bytes(serialization.Encoding.PEM)
    )
    key_path.write_bytes(
        pki.leaf_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(cert_path, key_path)
    client_context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client_context.check_hostname = False
    client_context.verify_mode = ssl.CERT_NONE
    client_in, client_out, server_in, server_out = [ssl.MemoryBIO() for _ in range(4)]
    client = client_context.wrap_bio(
        client_in, client_out, server_hostname="www.example.org"
    )
    server = server_context.wrap_bio(server_in, server_out, server_side=True)
    complete = set()
    # Exchange actual TLS records entirely in memory, without network permissions.
    for _ in range(20):
        for connection in (client, server):
            try:
                connection.do_handshake()
                complete.add(connection)
            except (ssl.SSLWantReadError, ssl.SSLWantWriteError):
                pass
        if client_out.pending:
            server_in.write(client_out.read())
        if server_out.pending:
            client_in.write(server_out.read())
        if len(complete) == 2:
            break
    assert len(complete) == 2
    chain = _socket_chain(client)
    assert chain == [_der(pki.leaf), _der(pki.intermediate)]
    assert client.version() in ("TLSv1.2", "TLSv1.3")
    assert (
        analyze_chain("www.example.org", chain, pki.bundle)["validation"]["status"]
        == "valid"
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("WWW.Example.org.", "www.example.org"),
        ("https://www.example.org:443/path?q=1", "www.example.org"),
        ("bücher.example", "xn--bcher-kva.example"),
    ],
)
def test_hostname_normalization(value, expected):
    assert normalize_target(value) == (expected, 443)


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        "localhost",
        "127.0.0.1",
        "::1",
        "127.1",
        "2130706433",
        "http://example.org",
        "https://user:secret@example.org",
        "https://example.org:65536",
        "example.org/path",
        "a..example.org",
        "-bad.example.org",
        "example.org\n",
        "example.org evil",
        "<svg/onload=alert(1)>",
    ],
)
def test_invalid_targets_are_rejected(value):
    with pytest.raises(DiagnosticError):
        normalize_target(value)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "::1",
        "0.0.0.0",
        "::",
        "255.255.255.255",
        "224.0.0.1",
        "ff02::1",
        "169.254.169.254",
        "fe80::1",
        "::ffff:127.0.0.1",
        "::ffff:169.254.169.254",
    ],
)
def test_non_service_destinations_are_rejected(monkeypatch, address):
    import whatismyip.tls_diagnostics as tls

    monkeypatch.setattr(
        tls.dns.resolver.Resolver,
        "resolve",
        lambda *args, **kwargs: [SimpleNamespace(address=address)],
    )
    family = "ipv6" if ":" in address else "ipv4"
    with pytest.raises(RestrictedDestination):
        resolve_target("www.example.org", family, time.monotonic() + 5)


@pytest.mark.parametrize(
    "addresses",
    [
        ["8.8.8.8", "10.0.0.5"],
        ["10.0.0.5", "8.8.8.8"],
        ["172.16.0.5"],
        ["192.168.1.5"],
        ["100.64.2.5"],
        ["fd00::5"],
        ["fec0::5"],
        ["64:ff9b::a00:5"],
        ["2002:0808:0808::1"],
        ["::ffff:10.0.0.5"],
    ],
)
def test_private_and_translated_campus_targets_are_supported(monkeypatch, addresses):
    import whatismyip.tls_diagnostics as tls

    monkeypatch.setattr(
        tls.dns.resolver.Resolver,
        "resolve",
        lambda *args, **kwargs: [
            SimpleNamespace(address=address) for address in addresses
        ],
    )
    family = "ipv6" if ":" in addresses[0] else "ipv4"
    assert resolve_target("www.example.org", family, time.monotonic() + 5) == str(
        ipaddress.ip_address(addresses[0])
    )


def test_mixed_dns_answer_with_non_service_address_is_rejected(monkeypatch):
    import whatismyip.tls_diagnostics as tls

    monkeypatch.setattr(
        tls.dns.resolver.Resolver,
        "resolve",
        lambda *args, **kwargs: [
            SimpleNamespace(address="10.0.0.5"),
            SimpleNamespace(address="127.0.0.1"),
        ],
    )
    with pytest.raises(RestrictedDestination):
        resolve_target("www.example.org", "ipv4", time.monotonic() + 5)


@pytest.mark.parametrize("port", [443, 3000])
def test_numeric_socket_destination_preserves_sni(monkeypatch, pki, port):
    import whatismyip.tls_diagnostics as tls

    calls = {}

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get_unverified_chain(self):
            return [_der(pki.leaf), _der(pki.intermediate)]

        def version(self):
            return "TLSv1.3"

        def cipher(self):
            return ("TLS_AES_256_GCM_SHA384", "TLSv1.3", 256)

    class Raw(Connection):
        def settimeout(self, timeout):
            assert 0 < timeout <= 5

        def connect(self, target):
            calls["target"] = target

    class Context:
        def wrap_socket(self, raw, server_hostname):
            calls["sni"] = server_hostname
            return Connection()

    monkeypatch.setattr(tls.socket, "socket", lambda *args: Raw())
    monkeypatch.setattr(tls.ssl, "SSLContext", lambda *args: Context())
    chain, connection = observe_tls(
        "www.example.org", "8.8.8.8", time.monotonic() + 5, port
    )
    assert calls == {"target": ("8.8.8.8", port), "sni": "www.example.org"}
    assert len(chain) == 2
    assert connection["tls_version"] == "TLSv1.3"


def test_cpython_chain_adapter_and_unsupported_runtime(pki):
    class LegacyCertificate:
        def public_bytes(self):
            return pki.leaf.public_bytes(serialization.Encoding.PEM).decode()

    connection = SimpleNamespace(
        _sslobj=SimpleNamespace(get_unverified_chain=lambda: [LegacyCertificate()])
    )
    assert _socket_chain(connection) == [_der(pki.leaf)]
    with pytest.raises(DiagnosticError, match="runtime"):
        _socket_chain(SimpleNamespace())


def test_connection_timeout_is_actionable(monkeypatch):
    import whatismyip.tls_diagnostics as tls

    monkeypatch.setattr(tls, "resolve_target", lambda *args: "8.8.8.8")

    def timeout(*args):
        raise TimeoutError

    monkeypatch.setattr(tls, "observe_tls", timeout)
    with pytest.raises(DiagnosticError, match="timed out"):
        inspect_certificate("www.example.org", "ipv4", 5)


@pytest.fixture
def app(tmp_path):
    app = create_app(
        {"TESTING": True, "METRICS_DB_PATH": str(tmp_path / "metrics.sqlite3")}
    )
    # Local operational settings must not alter these default-policy tests.
    app.config.update(
        TLS_DIAGNOSTICS_ENABLED=True,
        TLS_DIAGNOSTICS_IPV6_ENABLED=True,
        CAMPUS_NETWORKS=[
            ipaddress.ip_network("192.0.2.0/24"),
            ipaddress.ip_network("2001:db8:1::/48"),
        ],
    )
    from flask.testing import FlaskClient

    class CampusClient(FlaskClient):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.environ_base["REMOTE_ADDR"] = "192.0.2.10"

    app.test_client_class = CampusClient
    return app


def test_feature_disabled_hides_page_api_and_navigation(app):
    app.config["TLS_DIAGNOSTICS_ENABLED"] = False
    client = app.test_client()
    assert client.get("/tls-diagnostics").status_code == 404
    assert (
        client.post(
            "/api/tls-diagnostics", json={"hostname": "example.org"}
        ).status_code
        == 404
    )
    assert b'href="/tls-diagnostics"' not in client.get("/about").data


def test_loopback_forwarding_does_not_authenticate_outside_clients(app):
    client = app.test_client()
    options = {
        "environ_overrides": {"REMOTE_ADDR": "8.8.8.8"},
        "headers": {"X-Forwarded-For": "127.0.0.1"},
    }
    page = client.get("/tls-diagnostics", **options)
    assert page.status_code == 200
    assert b"Campus connection required" in page.data
    assert b'id="tls-form"' not in page.data
    assert (
        client.post(
            "/api/tls-diagnostics", json={"hostname": "example.org"}, **options
        ).status_code
        == 403
    )


def test_enabled_page_has_accessible_controls_and_no_store(app):
    response = app.test_client().get("/tls-diagnostics")
    assert response.status_code == 200
    assert response.cache_control.no_store
    assert b'for="tls-hostname"' in response.data
    assert b'aria-live="polite"' in response.data
    assert b'<meta name="robots" content="index, follow">' in response.data
    assert b"Revocation is not checked" in response.data


def test_api_keeps_invalid_chain_as_a_report_and_does_not_store(app, monkeypatch, pki):
    import whatismyip.routes.tls as routes

    report = analyze_chain("example.org", [_der(pki.leaf)], pki.bundle)
    monkeypatch.setattr(routes, "inspect_certificate", lambda *args: report)
    response = app.test_client().post(
        "/api/tls-diagnostics", json={"hostname": "https://example.org/path"}
    )
    assert response.status_code == 200
    assert response.json["validation"]["status"] == "invalid"
    assert response.cache_control.no_store


def test_rate_and_concurrency_limits_precede_network_work(app, monkeypatch):
    import whatismyip.routes.tls as routes

    calls = []
    monkeypatch.setattr(
        routes, "inspect_certificate", lambda *args: calls.append(args) or {"ok": True}
    )
    app.config["TLS_DIAGNOSTICS_RATE_LIMIT"] = 1
    client = app.test_client()
    assert (
        client.post(
            "/api/tls-diagnostics", json={"hostname": "example.org"}
        ).status_code
        == 200
    )
    response = client.post("/api/tls-diagnostics", json={"hostname": "example.org"})
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"
    assert len(calls) == 1
    limiter = DiagnosticLimiter()
    assert limiter.acquire("a", 10, 10, 1)
    assert not limiter.acquire("b", 10, 10, 1)
    limiter.release()
    assert limiter.acquire("b", 10, 10, 1)


def test_failed_check_releases_concurrency_slot(app, monkeypatch):
    import whatismyip.routes.tls as routes

    def fail(*args):
        raise DiagnosticError("The TLS connection timed out.")

    monkeypatch.setattr(routes, "inspect_certificate", fail)
    response = app.test_client().post(
        "/api/tls-diagnostics", json={"hostname": "example.org"}
    )
    assert response.status_code == 422
    assert response.json["error"] == "The TLS connection timed out."
    assert app.extensions["tls_diagnostics_limiter"].inflight == 0


def test_oversized_request_returns_json_before_network_work(app):
    response = app.test_client().post(
        "/api/tls-diagnostics",
        data='{"hostname":"' + "a" * 20000 + '"}',
        content_type="application/json",
    )
    assert response.status_code == 413
    assert "too large" in response.json["error"]
    assert response.cache_control.no_store


def test_globally_routed_campus_target_can_be_inspected(app, monkeypatch, pki):
    import whatismyip.tls_diagnostics as tls

    # Generic public address; no deployment certificate or campus mapping.
    app.config["CAMPUS_NETWORKS"].append(ipaddress.ip_network("8.8.8.0/24"))
    app.config["TLS_DIAGNOSTICS_CA_BUNDLE"] = pki.bundle
    monkeypatch.setattr(
        tls.dns.resolver.Resolver,
        "resolve",
        lambda *args, **kwargs: [SimpleNamespace(address="8.8.8.8")],
    )
    calls = []

    def observe(hostname, address, deadline, port):
        calls.append((hostname, address, port))
        return [_der(pki.leaf), _der(pki.intermediate)], {
            "tls_version": "TLSv1.3",
            "cipher": "TEST",
            "cipher_bits": 256,
        }

    monkeypatch.setattr(tls, "observe_tls", observe)
    response = app.test_client().post(
        "/api/tls-diagnostics", json={"hostname": "www.example.org"}
    )
    assert response.status_code == 200
    assert response.json["validation"]["status"] == "valid"
    assert calls == [("www.example.org", "8.8.8.8", 443)]


@pytest.mark.parametrize(
    "client_address",
    [
        "192.0.2.10",
        "2001:db8:1::10",
        "10.20.30.40",
        "172.16.1.10",
        "192.168.1.10",
        "100.64.1.10",
        "fd00::10",
    ],
)
@pytest.mark.parametrize(
    "target_address",
    [
        "8.8.8.8",
        "2001:4860:4860::8888",
        "10.0.0.5",
        "172.16.0.5",
        "192.168.1.5",
        "100.64.2.5",
        "fd00::5",
    ],
)
def test_campus_locations_can_inspect_public_and_private_sites(
    app, monkeypatch, pki, client_address, target_address
):
    import whatismyip.tls_diagnostics as tls

    app.config["CAMPUS_NETWORKS"].extend(
        [
            ipaddress.ip_network("10.0.0.0/8"),
            ipaddress.ip_network("172.16.0.0/12"),
            ipaddress.ip_network("192.168.0.0/16"),
            ipaddress.ip_network("100.64.0.0/10"),
            ipaddress.ip_network("fc00::/7"),
        ]
    )
    app.config["TLS_DIAGNOSTICS_CA_BUNDLE"] = pki.bundle
    monkeypatch.setattr(
        tls.dns.resolver.Resolver,
        "resolve",
        lambda *args, **kwargs: [SimpleNamespace(address=target_address)],
    )
    calls = []

    def observe(hostname, address, deadline, port):
        calls.append((hostname, address, port))
        return [_der(pki.leaf), _der(pki.intermediate)], {
            "tls_version": "TLSv1.3",
            "cipher": "TEST",
            "cipher_bits": 256,
        }

    monkeypatch.setattr(tls, "observe_tls", observe)
    response = app.test_client().post(
        "/api/tls-diagnostics",
        json={
            "hostname": "https://www.example.org:8443",
            "family": "ipv6" if ":" in target_address else "ipv4",
        },
        environ_overrides={"REMOTE_ADDR": client_address},
    )
    assert response.status_code == 200
    assert response.json["validation"]["status"] == "valid"
    assert response.json["address"] == target_address
    assert calls == [("www.example.org", target_address, 8443)]


@pytest.mark.parametrize(
    "value,expected",
    [
        ("https://www.example.org:3000/path", ("www.example.org", 3000)),
        ("www.example.org:3000", ("www.example.org", 3000)),
        ("www.example.org", ("www.example.org", 443)),
    ],
)
def test_custom_https_target_preserves_port(value, expected):
    assert normalize_target(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "https://example.org:0",
        "https://example.org:65536",
        "https://example.org:-1",
        "https://example.org:abc",
        "https://user:pass@example.org:3000",
        "http://example.org:3000",
        "https://127.0.0.1:3000",
    ],
)
def test_invalid_custom_https_targets_are_rejected(value):
    with pytest.raises(DiagnosticError):
        normalize_target(value)


@pytest.mark.parametrize("port", [443, 3000, 8443, 65535])
def test_custom_https_port_is_passed_to_inspector(app, monkeypatch, port):
    import whatismyip.routes.tls as routes

    calls = []
    monkeypatch.setattr(
        routes, "inspect_certificate", lambda *args: calls.append(args) or {"ok": True}
    )
    response = app.test_client().post(
        "/api/tls-diagnostics", json={"hostname": f"https://www.example.org:{port}"}
    )
    assert response.status_code == 200
    assert calls[0][-1] == port


def test_restricted_destination_reports_endpoint_without_override_guidance(
    app, monkeypatch
):
    import whatismyip.routes.tls as routes

    def restricted(*args):
        raise RestrictedDestination()

    monkeypatch.setattr(routes, "inspect_certificate", restricted)
    response = app.test_client().post(
        "/api/tls-diagnostics", json={"hostname": "campus.example.org"}
    )
    assert response.status_code == 422
    assert "campus.example.org:443" in response.json["error"]
    assert "local_target_allowlist" not in response.json["error"]
    assert app.extensions["tls_diagnostics_limiter"].inflight == 0


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"hostname": "localhost"},
        {"hostname": "example.org", "family": "bogus"},
        [],
        None,
    ],
)
def test_invalid_api_requests(app, data):
    response = app.test_client().post("/api/tls-diagnostics", json=data)
    assert response.status_code in (400, 415)


def test_tls_configuration_resource_limits_are_bounded(tmp_path, monkeypatch):
    import whatismyip.site_config as config

    path = tmp_path / "config.toml"
    monkeypatch.setattr(config, "SITE_CONFIG_PATH", str(path))
    path.write_text(
        "[campus]\nnetworks = []\n[tls_diagnostics]\nenabled = true\ntimeout_seconds = 100\nmax_concurrent_checks = 500\n"
    )
    app = create_app(
        {"TESTING": True, "METRICS_DB_PATH": str(tmp_path / "metrics.sqlite3")}
    )
    assert app.config["TLS_DIAGNOSTICS_ENABLED"] is True
    assert app.config["TLS_DIAGNOSTICS_TIMEOUT"] == 15
    assert app.config["TLS_DIAGNOSTICS_MAX_CONCURRENT"] == 2


@pytest.mark.parametrize(
    "address,expected",
    [
        ("192.0.2.10", 200),
        ("2001:db8:1::10", 200),
        ("198.51.100.10", 403),
        ("2001:db8:2::10", 403),
        ("127.0.0.1", 403),
        ("invalid", 403),
    ],
)
def test_page_inputs_and_api_require_campus_clients(
    app, monkeypatch, address, expected
):
    import whatismyip.routes.tls as routes

    calls = []
    monkeypatch.setattr(
        routes, "inspect_certificate", lambda *args: calls.append(args) or {"ok": True}
    )
    client = app.test_client()
    options = {"environ_overrides": {"REMOTE_ADDR": address}}
    page = client.get("/tls-diagnostics", **options)
    assert page.status_code == 200
    assert (b'id="tls-form"' in page.data) is (expected == 200)
    assert (b"/static/js/tls-diagnostics.js" in page.data) is (expected == 200)
    response = client.post(
        "/api/tls-diagnostics", json={"hostname": "example.org"}, **options
    )
    assert response.status_code == expected
    assert len(calls) == (1 if expected == 200 else 0)
    # Other pages remain public regardless of the diagnostic's access policy.
    assert client.get("/faq", **options).status_code == 200


def test_outside_caller_cannot_discover_dns_or_consume_check_slots(app, monkeypatch):
    import whatismyip.tls_diagnostics as tls

    def unexpected_dns(*args, **kwargs):
        pytest.fail("Unauthorized request reached DNS")

    monkeypatch.setattr(tls.dns.resolver.Resolver, "resolve", unexpected_dns)
    client = app.test_client()
    options = {"environ_overrides": {"REMOTE_ADDR": "198.51.100.10"}}
    responses = [
        client.post("/api/tls-diagnostics", json={"hostname": name}, **options)
        for name in ["existing.campus.example", "missing.campus.example", "localhost"]
    ]
    assert all(response.status_code == 403 for response in responses)
    assert responses[0].json == responses[1].json == responses[2].json
    limiter = app.extensions["tls_diagnostics_limiter"]
    assert limiter.inflight == 0
    assert not limiter.global_checks


def test_client_supplied_prefix_cannot_override_reported_ingress_client(
    app, monkeypatch
):
    import whatismyip.routes.tls as routes

    monkeypatch.setattr(
        routes,
        "inspect_certificate",
        lambda *args: pytest.fail("Outside caller reached inspector"),
    )
    options = {
        "environ_overrides": {"REMOTE_ADDR": "203.0.113.10"},
        "headers": {"X-Forwarded-For": "192.0.2.10, 198.51.100.10, 203.0.113.11"},
    }
    client = app.test_client()
    page = client.get("/tls-diagnostics", **options)
    assert page.status_code == 200
    assert b"Campus connection required" in page.data
    assert b'id="tls-form"' not in page.data
    assert (
        client.post(
            "/api/tls-diagnostics", json={"hostname": "example.org"}, **options
        ).status_code
        == 403
    )


@pytest.mark.parametrize(
    "peer,forwarded,expected",
    [
        ("192.0.2.10", None, 200),
        ("198.51.100.10", None, 403),
        ("203.0.113.10", "192.0.2.10", 200),
        ("203.0.113.10", "2001:db8:1::10", 200),
        ("203.0.113.10", "192.0.2.10, 203.0.113.11", 200),
        ("203.0.113.10", "192.0.2.10, 198.51.100.10, 203.0.113.11", 403),
        ("203.0.113.10", "198.51.100.10, 192.0.2.10, 203.0.113.11", 200),
        ("203.0.113.10", "127.0.0.1", 403),
        ("203.0.113.10", "::ffff:127.0.0.1", 403),
        ("203.0.113.10", "invalid", 403),
        ("127.0.0.1", "192.0.2.10", 200),
        ("::1", "2001:db8:1::10", 200),
        ("127.0.0.1", "198.51.100.10", 403),
    ],
)
def test_campus_access_uses_shared_client_address_layout(
    app, monkeypatch, peer, forwarded, expected
):
    import whatismyip.routes.tls as routes

    calls = []
    monkeypatch.setattr(
        routes, "inspect_certificate", lambda *args: calls.append(args) or {"ok": True}
    )
    options = {
        "environ_overrides": {"REMOTE_ADDR": peer},
        "headers": {} if forwarded is None else {"X-Forwarded-For": forwarded},
    }
    client = app.test_client()
    page = client.get("/tls-diagnostics", **options)
    assert page.status_code == 200
    assert (b'id="tls-form"' in page.data) is (expected == 200)
    assert (b"/static/js/tls-diagnostics.js" in page.data) is (expected == 200)
    assert (
        client.post(
            "/api/tls-diagnostics", json={"hostname": "example.org"}, **options
        ).status_code
        == expected
    )
    assert len(calls) == (1 if expected == 200 else 0)


def test_forwarded_clients_have_separate_rate_limits(app, monkeypatch):
    import whatismyip.routes.tls as routes

    app.config.update(
        TLS_DIAGNOSTICS_RATE_LIMIT=1,
    )
    monkeypatch.setattr(routes, "inspect_certificate", lambda *args: {"ok": True})
    client = app.test_client()

    def check(address):
        return client.post(
            "/api/tls-diagnostics",
            json={"hostname": "example.org"},
            environ_overrides={"REMOTE_ADDR": "198.51.100.10"},
            headers={"X-Forwarded-For": address},
        )

    assert check("192.0.2.10").status_code == 200
    assert check("192.0.2.11").status_code == 200
    assert check("192.0.2.10").status_code == 429


@pytest.mark.parametrize("peer", ["127.0.0.1", "127.0.0.2", "::1", "::ffff:127.0.0.1"])
def test_localhost_has_no_automatic_campus_access(app, monkeypatch, peer):
    import whatismyip.tls_diagnostics as tls

    # A stale local-only setting must not restore the old automatic bypass.
    app.config["TLS_DIAGNOSTICS_LOCAL_ONLY"] = True
    monkeypatch.setattr(
        tls.dns.resolver.Resolver,
        "resolve",
        lambda *args, **kwargs: pytest.fail("Unauthorized request reached DNS"),
    )
    client = app.test_client()
    options = {"environ_overrides": {"REMOTE_ADDR": peer}}
    page = client.get("/tls-diagnostics", **options)
    assert page.status_code == 200
    assert b"Campus connection required" in page.data
    assert b'id="tls-form"' not in page.data
    assert client.get("/tls-diagnostics/", **options).status_code == 308
    response = client.post(
        "/api/tls-diagnostics", json={"hostname": "example.org"}, **options
    )
    assert response.status_code == 403
    assert (
        response.json["error"]
        == "Certificate diagnostics is available only to campus clients."
    )
    assert not app.extensions["tls_diagnostics_limiter"].global_checks


@pytest.mark.parametrize(
    "peer,forwarded",
    [
        ("192.0.2.10", None),
        ("198.51.100.10", None),
        ("127.0.0.1", None),
        ("127.0.0.1", "192.0.2.10"),
        ("127.0.0.1", "198.51.100.10"),
        ("203.0.113.10", "192.0.2.10, 198.51.100.10, 203.0.113.11"),
    ],
)
def test_tls_inputs_and_dns_page_make_the_same_campus_access_decision(
    app, peer, forwarded
):
    app.config.update(DNS_LOOKUP_ENABLED=True, DNS_LOOKUP_PAGE_CAMPUS_ONLY=True)
    client = app.test_client()
    options = {
        "environ_overrides": {"REMOTE_ADDR": peer},
        "headers": {} if forwarded is None else {"X-Forwarded-For": forwarded},
    }
    tls = client.get("/tls-diagnostics", **options)
    dns = client.get("/dns-lookup", **options)
    assert tls.status_code == 200
    assert (b'id="tls-form"' in tls.data) is (dns.status_code == 200)
    assert dns.status_code in (200, 403)


def test_missing_campus_networks_denies_hosted_access(app):
    app.config.update(CAMPUS_NETWORKS=[])
    client = app.test_client()
    options = {"environ_overrides": {"REMOTE_ADDR": "192.0.2.10"}}
    page = client.get("/tls-diagnostics", **options)
    assert page.status_code == 200
    assert b'id="tls-form"' not in page.data
    assert (
        client.post(
            "/api/tls-diagnostics", json={"hostname": "example.org"}, **options
        ).status_code
        == 403
    )


@pytest.mark.parametrize("vpn_url", ["", "https://vpn.example.edu/instructions"])
def test_offcampus_page_explains_access_without_inputs_or_network_work(
    app, monkeypatch, vpn_url
):
    import whatismyip.tls_diagnostics as tls

    app.config["VPN_INSTALL_URL"] = vpn_url
    monkeypatch.setattr(
        tls.dns.resolver.Resolver,
        "resolve",
        lambda *args, **kwargs: pytest.fail("Information page reached DNS"),
    )
    response = app.test_client().get(
        "/tls-diagnostics", environ_overrides={"REMOTE_ADDR": "198.51.100.10"}
    )
    assert response.status_code == 200
    assert response.cache_control.no_store
    assert response.cache_control.private
    assert b"Campus connection required" in response.data
    assert b"currently identified as off campus" in response.data
    assert b"campus VPN" in response.data
    assert b'id="tls-form"' not in response.data
    assert b'id="tls-hostname"' not in response.data
    assert b'id="tls-family"' not in response.data
    assert b'id="tls-submit"' not in response.data
    assert b'id="tls-results"' not in response.data
    assert b"/static/js/tls-diagnostics.js" not in response.data
    assert (b"Campus VPN instructions" in response.data) is bool(vpn_url)
    if vpn_url:
        assert vpn_url.encode() in response.data
    assert not app.extensions["tls_diagnostics_limiter"].global_checks


def test_campus_page_keeps_controls_and_script_without_offcampus_notice(app):
    response = app.test_client().get("/tls-diagnostics")
    assert response.status_code == 200
    assert b'id="tls-form"' in response.data
    assert b"/static/js/tls-diagnostics.js" in response.data
    assert b"Campus connection required" not in response.data


@pytest.mark.parametrize(
    "result,family,expected_outcome,http_status",
    [
        ({"validation": {"status": "valid"}}, "ipv4", "valid", 200),
        ({"validation": {"status": "invalid"}}, "ipv6", "invalid", 200),
        (DiagnosticError("DNS unavailable"), "ipv4", "error", 422),
        (RestrictedDestination(), "ipv6", "error", 422),
    ],
)
def test_check_metrics_record_outcomes_without_targets(
    app, monkeypatch, result, family, expected_outcome, http_status
):
    import whatismyip.routes.tls as routes

    def inspect(*args):
        if isinstance(result, Exception):
            raise result
        return {**result, "hostname": "private.example.org", "address": "10.1.2.3"}

    monkeypatch.setattr(routes, "inspect_certificate", inspect)
    # Metrics writes must not hold an expensive check slot.
    original_log = routes.log_metrics_event

    def log(*args, **kwargs):
        assert app.extensions["tls_diagnostics_limiter"].inflight == 0
        original_log(*args, **kwargs)

    monkeypatch.setattr(routes, "log_metrics_event", log)
    response = app.test_client().post(
        "/api/tls-diagnostics",
        json={"hostname": "private.example.org", "family": family},
    )
    assert response.status_code == http_status
    with sqlite3.connect(app.config["METRICS_DB_PATH"]) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM metrics_events").fetchall()
    assert len(rows) == 1
    row = dict(rows[0])
    assert row["event_type"] == "tls_check"
    assert row["ip_version"] == (6 if family == "ipv6" else 4)
    assert row["is_campus"] == 1
    assert row["tls_check_outcome"] == expected_outcome
    assert {key for key, value in row.items() if value is not None} == {
        "id",
        "created_at",
        "event_type",
        "ip_version",
        "is_campus",
        "tls_check_outcome",
    }


@pytest.mark.parametrize(
    "rejection", ["disabled", "off_campus", "malformed", "not_json", "busy"]
)
def test_rejected_checks_do_not_record_execution_metrics(app, monkeypatch, rejection):
    import whatismyip.routes.tls as routes

    monkeypatch.setattr(
        routes,
        "inspect_certificate",
        lambda *args: pytest.fail("Rejected request reached TLS"),
    )
    options = {"json": {"hostname": "example.org"}}
    expected = 400
    if rejection == "disabled":
        app.config["TLS_DIAGNOSTICS_ENABLED"] = False
        expected = 404
    elif rejection == "off_campus":
        options["environ_overrides"] = {"REMOTE_ADDR": "198.51.100.10"}
        expected = 403
    elif rejection == "malformed":
        options["json"] = {"hostname": "https://"}
    elif rejection == "not_json":
        options = {"data": "hostname=example.org"}
        expected = 415
    else:
        monkeypatch.setattr(
            app.extensions["tls_diagnostics_limiter"], "acquire", lambda *args: False
        )
        expected = 429
    assert (
        app.test_client().post("/api/tls-diagnostics", **options).status_code
        == expected
    )
    with sqlite3.connect(app.config["METRICS_DB_PATH"]) as conn:
        assert conn.execute("SELECT COUNT(*) FROM metrics_events").fetchone()[0] == 0


def test_certificate_page_views_include_off_campus_information(app):
    client = app.test_client()
    assert client.get("/tls-diagnostics").status_code == 200
    assert (
        client.get(
            "/tls-diagnostics", environ_overrides={"REMOTE_ADDR": "198.51.100.10"}
        ).status_code
        == 200
    )
    assert client.get("/tls-diagnostics/").status_code == 308
    app.config["TLS_DIAGNOSTICS_ENABLED"] = False
    assert client.get("/tls-diagnostics").status_code == 404
    with sqlite3.connect(app.config["METRICS_DB_PATH"]) as conn:
        assert conn.execute("SELECT page FROM page_views").fetchall() == [
            ("Certificates",),
            ("Certificates",),
        ]
        assert conn.execute("SELECT COUNT(*) FROM metrics_events").fetchone()[0] == 0


@pytest.mark.parametrize(
    "content_type",
    ["application/x-www-form-urlencoded", "multipart/form-data", "text/plain"],
)
def test_browser_simple_requests_cannot_trigger_tls_checks(
    app, monkeypatch, content_type
):
    import whatismyip.routes.tls as routes

    monkeypatch.setattr(
        routes,
        "inspect_certificate",
        lambda *args: pytest.fail("Browser simple request reached TLS"),
    )
    response = app.test_client().post(
        "/api/tls-diagnostics",
        data='{"hostname":"example.org"}',
        content_type=content_type,
        headers={"Origin": "https://untrusted.example"},
    )
    assert response.status_code == 415
    assert "Access-Control-Allow-Origin" not in response.headers
    assert not app.extensions["tls_diagnostics_limiter"].global_checks
    with sqlite3.connect(app.config["METRICS_DB_PATH"]) as conn:
        assert conn.execute("SELECT COUNT(*) FROM metrics_events").fetchone()[0] == 0


def test_tls_api_does_not_grant_cross_origin_json_preflight(app, monkeypatch):
    import whatismyip.routes.tls as routes

    monkeypatch.setattr(
        routes,
        "inspect_certificate",
        lambda *args: pytest.fail("Preflight reached TLS"),
    )
    response = app.test_client().options(
        "/api/tls-diagnostics",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )
    assert "Access-Control-Allow-Origin" not in response.headers
    assert "Access-Control-Allow-Headers" not in response.headers
    assert not app.extensions["tls_diagnostics_limiter"].global_checks


@pytest.mark.parametrize("trusted", [True, False])
def test_misordered_supplied_issuer_is_reported_independently_of_trust(
    pki, tmp_path, trusted
):
    bundle = pki.bundle
    if not trusted:
        key = ec.generate_private_key(ec.SECP256R1())
        unrelated_root = _certificate(
            _name("Unrelated Root"), key, _name("Unrelated Root"), key, ca=True
        )
        path = tmp_path / "unrelated.pem"
        path.write_bytes(unrelated_root.public_bytes(serialization.Encoding.PEM))
        bundle = str(path)
    result = analyze_chain(
        "www.example.org",
        [_der(pki.leaf), _der(pki.root), _der(pki.intermediate)],
        bundle,
    )
    findings = [f for f in result["findings"] if f.get("code") == "chain_order"]
    assert len(findings) == 1
    assert findings[0]["severity"] == "warning"
    assert "certificate 3 directly issues certificate 1" in findings[0]["message"]
    assert "stricter clients can fail" in findings[0]["message"]
    assert result["validation"]["status"] == ("valid" if trusted else "invalid")
    assert [c["label"] for c in result["supplied_chain"]] == [
        "www.example.org",
        "Test Root",
        "Test Intermediate",
    ]
    assert any("Sending a root" in f["message"] for f in result["findings"])


@pytest.mark.parametrize("include_root", [False, True])
def test_ordered_chain_has_no_order_finding(pki, include_root):
    chain = [_der(pki.leaf), _der(pki.intermediate)]
    if include_root:
        chain.append(_der(pki.root))
    result = analyze_chain("www.example.org", chain, pki.bundle)
    assert result["validation"]["status"] == "valid"
    assert not any(f.get("code") == "chain_order" for f in result["findings"])


def test_deeper_misordered_intermediate_is_reported(pki):
    key = ec.generate_private_key(ec.SECP256R1())
    lower = _certificate(
        _name("Lower Intermediate"),
        key,
        pki.intermediate.subject,
        pki.intermediate_key,
        ca=True,
    )
    leaf = _certificate(_name("www.example.org"), pki.leaf_key, lower.subject, key)
    result = analyze_chain(
        "www.example.org",
        [_der(leaf), _der(lower), _der(pki.root), _der(pki.intermediate)],
        pki.bundle,
    )
    assert result["validation"]["status"] == "valid"
    finding = next(f for f in result["findings"] if f.get("code") == "chain_order")
    assert "certificate 4 directly issues certificate 2" in finding["message"]


def test_issuer_name_match_without_valid_signature_does_not_prove_order(pki):
    wrong_key = ec.generate_private_key(ec.SECP256R1())
    wrong_issuer = _certificate(
        pki.intermediate.subject, wrong_key, pki.root.subject, pki.root_key, ca=True
    )
    result = analyze_chain(
        "www.example.org",
        [_der(pki.leaf), _der(pki.root), _der(wrong_issuer)],
        pki.bundle,
    )
    assert result["validation"]["status"] == "invalid"
    assert not any(f.get("code") == "chain_order" for f in result["findings"])


def test_missing_issuer_and_unused_trailing_certificates_do_not_imply_order(pki):
    result = analyze_chain(
        "www.example.org", [_der(pki.leaf), _der(pki.root)], pki.bundle
    )
    assert result["validation"]["status"] == "invalid"
    assert not any(f.get("code") == "chain_order" for f in result["findings"])

    result = analyze_chain(
        "www.example.org",
        [_der(pki.leaf), _der(pki.intermediate), _der(pki.root), _der(pki.leaf)],
        pki.bundle,
    )
    assert result["validation"]["status"] == "valid"
    assert not any(f.get("code") == "chain_order" for f in result["findings"])


@pytest.mark.parametrize("enabled", [False, True])
def test_ipv6_selector_reflects_server_configuration(app, enabled):
    app.config["TLS_DIAGNOSTICS_IPV6_ENABLED"] = enabled
    response = app.test_client().get("/tls-diagnostics")
    assert response.status_code == 200
    assert response.data.count(b'id="tls-family"') == 1
    if enabled:
        assert b'aria-describedby="tls-family-help"' in response.data
        assert b'<option value="ipv6">IPv6</option>' in response.data
        assert b"IPv6 checks are not enabled" not in response.data
    else:
        assert b'<select class="form-select" id="tls-family"' not in response.data
        assert b'<input type="hidden" id="tls-family" value="ipv4">' in response.data
        assert (
            b"Checks use IPv4. IPv6 checks are not enabled on this server."
            in response.data
        )
        assert b'class="col-md-10"' in response.data


def test_disabled_ipv6_requests_stop_before_dns_slots_and_metrics(app, monkeypatch):
    import whatismyip.tls_diagnostics as tls

    app.config["TLS_DIAGNOSTICS_IPV6_ENABLED"] = False
    monkeypatch.setattr(
        tls.dns.resolver.Resolver,
        "resolve",
        lambda *args, **kwargs: pytest.fail("Disabled IPv6 request reached DNS"),
    )
    response = app.test_client().post(
        "/api/tls-diagnostics", json={"hostname": "www.example.org", "family": "ipv6"}
    )
    assert response.status_code == 422
    assert response.json == {
        "error": "IPv6 certificate checks are not enabled on this server. Choose IPv4."
    }
    assert response.cache_control.no_store
    limiter = app.extensions["tls_diagnostics_limiter"]
    assert limiter.inflight == 0
    assert not limiter.global_checks
    with sqlite3.connect(app.config["METRICS_DB_PATH"]) as conn:
        assert conn.execute("SELECT COUNT(*) FROM metrics_events").fetchone()[0] == 0


def test_ipv6_clients_can_run_ipv4_checks_with_ipv6_egress_disabled(app, monkeypatch):
    import whatismyip.routes.tls as routes

    app.config["TLS_DIAGNOSTICS_IPV6_ENABLED"] = False
    calls = []
    monkeypatch.setattr(
        routes,
        "inspect_certificate",
        lambda *args: calls.append(args) or {"validation": {"status": "valid"}},
    )
    response = app.test_client().post(
        "/api/tls-diagnostics",
        json={"hostname": "www.example.org", "family": "ipv4"},
        environ_overrides={"REMOTE_ADDR": "2001:db8:1::10"},
    )
    assert response.status_code == 200
    assert len(calls) == 1
    assert calls[0][1] == "ipv4"


@pytest.mark.parametrize(
    "configured,expected", [(None, False), (False, False), (True, True)]
)
def test_ipv6_egress_config_is_opt_in(tmp_path, monkeypatch, configured, expected):
    import whatismyip.site_config as config

    path = tmp_path / "config.toml"
    text = "[tls_diagnostics]\nenabled = true\n"
    if configured is not None:
        text += "ipv6_enabled = " + str(configured).lower() + "\n"
    path.write_text(text)
    monkeypatch.setattr(config, "SITE_CONFIG_PATH", str(path))
    app = create_app(
        {"TESTING": True, "METRICS_DB_PATH": str(tmp_path / "metrics.sqlite3")}
    )
    assert app.config["TLS_DIAGNOSTICS_IPV6_ENABLED"] is expected


@pytest.mark.parametrize(
    "family,error_number,message",
    [
        ("ipv6", errno.ENETUNREACH, "no IPV6 route to this site. Choose IPv4."),
        ("ipv6", errno.EAFNOSUPPORT, "cannot make an IPv6 connection. Choose IPv4."),
        ("ipv6", errno.EPROTONOSUPPORT, "cannot make an IPv6 connection. Choose IPv4."),
        ("ipv6", errno.EADDRNOTAVAIL, "cannot make an IPv6 connection. Choose IPv4."),
        ("ipv4", errno.ENETUNREACH, "no IPV4 route to this site."),
        ("ipv6", errno.ECONNREFUSED, "could not connect to this site's HTTPS service."),
    ],
)
def test_connection_errors_describe_server_egress_without_fallback(
    monkeypatch, family, error_number, message
):
    import whatismyip.tls_diagnostics as tls

    calls = []
    monkeypatch.setattr(
        tls,
        "resolve_target",
        lambda *args: "2001:db8::10" if family == "ipv6" else "192.0.2.10",
    )

    def observe(*args):
        calls.append(args)
        raise OSError(error_number, "Low-level environment details")

    monkeypatch.setattr(tls, "observe_tls", observe)
    with pytest.raises(DiagnosticError) as raised:
        inspect_certificate("www.example.org", family, 5)
    assert message in str(raised.value)
    assert "No certificate check was completed." in str(raised.value)
    assert "Low-level environment details" not in str(raised.value)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "remaining,validity,soon,days",
    [
        (timedelta(days=7, seconds=1), "current", False, 8),
        (timedelta(days=7), "current", True, 7),
        (timedelta(days=6), "current", True, 6),
        (timedelta(days=1), "current", True, 1),
        (timedelta(hours=1), "current", True, 1),
        (timedelta(0), "current", True, 0),
        (timedelta(seconds=-1), "expired", False, 0),
    ],
)
def test_seven_day_expiry_threshold_uses_exact_check_time(
    pki, remaining, validity, soon, days
):
    checked_at = pki.leaf.not_valid_after_utc - remaining
    details = certificate_details(pki.leaf, "server", checked_at)
    assert details["validity"] == validity
    assert details["expires_soon"] is soon
    assert details["expires_in_days"] == days


def test_future_certificate_dates_take_priority_over_expiry_warning(pki):
    checked_at = pki.leaf.not_valid_before_utc - timedelta(seconds=1)
    details = certificate_details(pki.leaf, "server", checked_at)
    assert details["validity"] == "not_yet_valid"
    assert details["expires_soon"] is False


@pytest.mark.parametrize("role", ["leaf", "intermediate", "root"])
def test_expiry_notices_cover_all_chain_roles_without_duplicates(pki, tmp_path, role):
    expires = datetime.now(UTC) + timedelta(days=5)
    leaf, intermediate, root = pki.leaf, pki.intermediate, pki.root
    if role == "leaf":
        leaf = _certificate(
            leaf.subject,
            pki.leaf_key,
            intermediate.subject,
            pki.intermediate_key,
            not_after=expires,
        )
    elif role == "intermediate":
        intermediate = _certificate(
            intermediate.subject,
            pki.intermediate_key,
            root.subject,
            pki.root_key,
            ca=True,
            not_after=expires,
        )
    else:
        root = _certificate(
            root.subject,
            pki.root_key,
            root.subject,
            pki.root_key,
            ca=True,
            not_after=expires,
        )
    bundle = tmp_path / "expiry-roots.pem"
    bundle.write_bytes(root.public_bytes(serialization.Encoding.PEM))
    result = analyze_chain(
        "www.example.org", [_der(leaf), _der(intermediate), _der(root)], str(bundle)
    )
    assert result["validation"]["status"] == "valid"
    index = {"leaf": 0, "intermediate": 1, "root": 2}[role]
    for chain in (result["supplied_chain"], result["verified_path"]):
        assert [c["expires_soon"] for c in chain] == [i == index for i in range(3)]
        assert chain[index]["validity"] == "current"
        assert chain[index]["expires_in_days"] == 5
    notices = [f for f in result["findings"] if f.get("code") == "expires_soon"]
    assert len(notices) == 1
    assert notices[0]["severity"] == "warning"
    assert notices[0]["sha256"] == result["supplied_chain"][index]["sha256"]
    assert "expires in 5 days" in notices[0]["message"]


def test_trust_bundle_only_expiring_root_gets_notice(pki, tmp_path):
    root = _certificate(
        pki.root.subject,
        pki.root_key,
        pki.root.subject,
        pki.root_key,
        ca=True,
        not_after=datetime.now(UTC) + timedelta(days=5),
    )
    bundle = tmp_path / "expiry-root-only.pem"
    bundle.write_bytes(root.public_bytes(serialization.Encoding.PEM))
    result = analyze_chain(
        "www.example.org", [_der(pki.leaf), _der(pki.intermediate)], str(bundle)
    )
    assert result["validation"]["status"] == "valid"
    notices = [f for f in result["findings"] if f.get("code") == "expires_soon"]
    assert len(notices) == 1
    assert notices[0]["sha256"] == result["verified_path"][-1]["sha256"]
    assert result["verified_path"][-1]["source"] == "trust_store"


def test_routine_renewal_and_expired_certificates_get_no_early_notice(pki):
    current = analyze_chain(
        "www.example.org", [_der(pki.leaf), _der(pki.intermediate)], pki.bundle
    )
    assert not any(f.get("code") == "expires_soon" for f in current["findings"])
    expired = _certificate(
        pki.leaf.subject,
        pki.leaf_key,
        pki.intermediate.subject,
        pki.intermediate_key,
        expired=True,
    )
    result = analyze_chain(
        "www.example.org", [_der(expired), _der(pki.intermediate)], pki.bundle
    )
    assert result["validation"]["status"] == "invalid"
    assert result["supplied_chain"][0]["validity"] == "expired"
    assert result["supplied_chain"][0]["expires_soon"] is False
    assert not any(f.get("code") == "expires_soon" for f in result["findings"])
