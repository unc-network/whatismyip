"""Bounded TLS observations and offline certificate-path validation.

No HTTP request, proxy, AIA download, OCSP request, or CRL download is made.
The socket connects to a checked numeric address, preserving the hostname as SNI.
"""

from __future__ import annotations

import errno
import hashlib
import ipaddress
import math
import re
import socket
import ssl
import time
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import certifi
import dns.exception
import dns.resolver
from cryptography import x509
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed448, ed25519, rsa
from cryptography.x509.oid import AuthorityInformationAccessOID, NameOID
from cryptography.x509.verification import PolicyBuilder, Store, VerificationError

from whatismyip.browser_trust import assess_browser_trust

_MAX_CHAIN_LENGTH = 12
_MAX_CHAIN_BYTES = 256 * 1024
_EXPIRY_WARNING_DAYS = 7


class DiagnosticError(ValueError):
    """A safe, actionable message for a failed observation."""


class RestrictedDestination(DiagnosticError):
    """Identify a destination-policy failure without exposing network inventory."""

    def __init__(self):
        super().__init__(
            "The hostname resolves to a restricted destination for this check."
        )


def normalize_target(value: object) -> tuple[str, int]:
    """Parse a hostname and explicit HTTPS port; authorization is separate."""
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        raise DiagnosticError("Enter a hostname or an HTTPS URL.")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise DiagnosticError("The hostname must not contain control characters.")
    value = value.strip()
    if any(ord(char) < 33 or ord(char) == 127 for char in value):
        raise DiagnosticError(
            "The hostname must not contain whitespace or control characters."
        )
    port = 443
    if "://" in value or ":" in value:
        try:
            parsed = urlsplit(value if "://" in value else "https://" + value)
            if (
                parsed.scheme != "https"
                or parsed.username is not None
                or parsed.password is not None
                or (parsed.port is not None and not 1 <= parsed.port <= 65535)
                or not parsed.hostname
            ):
                raise ValueError
            port = parsed.port if parsed.port is not None else 443
            value = parsed.hostname
        except ValueError as exc:
            raise DiagnosticError(
                "Use an HTTPS URL without credentials and a valid port (1–65535)."
            ) from exc
    value = value.rstrip(".")
    try:
        ipaddress.ip_address(value)
    except ValueError:
        pass
    else:
        raise DiagnosticError("Enter a DNS hostname rather than an IP address.")
    try:
        hostname = value.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise DiagnosticError("The hostname is not a valid DNS name.") from exc
    labels = hostname.split(".")
    if (
        len(hostname) > 253
        or len(labels) < 2
        or any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in labels
        )
        or labels[-1].isdigit()
    ):
        raise DiagnosticError(
            "Enter a fully qualified DNS hostname, such as www.example.org."
        )
    return hostname, port


def _remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise DiagnosticError("The certificate check timed out.")
    return remaining


def resolve_target(
    hostname: str,
    family: str,
    deadline: float,
) -> str:
    """Resolve a campus-reachable target once, including private addresses.

    Exclude non-service/local-machine destinations, not private campus networks.
    The route authorizes the campus client before calling this function.
    """
    resolver = dns.resolver.Resolver()
    try:
        answers = resolver.resolve(
            hostname,
            "A" if family == "ipv4" else "AAAA",
            lifetime=min(3.0, _remaining(deadline)),
            search=False,
        )
    except dns.exception.Timeout as exc:
        raise DiagnosticError("The DNS lookup timed out.") from exc
    except (dns.exception.DNSException, OSError) as exc:
        raise DiagnosticError(
            f"No usable {family.upper()} DNS answer was found."
        ) from exc

    addresses = [ipaddress.ip_address(answer.address) for answer in answers]
    if not addresses or len(addresses) > 16:
        raise DiagnosticError(
            "The hostname returned no addresses or too many addresses."
        )
    expected_version = 4 if family == "ipv4" else 6
    for address in addresses:
        destination = getattr(address, "ipv4_mapped", None) or address
        if (
            address.version != expected_version
            or destination.is_unspecified
            or destination.is_loopback
            or destination.is_link_local
            or destination.is_multicast
            or (destination.version == 4 and int(destination) == 0xFFFFFFFF)
        ):
            raise RestrictedDestination()
    return str(addresses[0])


def _socket_chain(connection: ssl.SSLSocket) -> list[bytes]:
    """Use the public API on 3.13+, and CPython's adapter on 3.11/3.12.

    Fail explicitly on unsupported runtimes rather than pretend the leaf is the
    entire chain. The private API is confined to this compatibility boundary.
    """
    getter = getattr(connection, "get_unverified_chain", None)
    if getter is None:
        getter = getattr(
            getattr(connection, "_sslobj", None), "get_unverified_chain", None
        )
    if getter is None:
        raise DiagnosticError(
            "This Python runtime cannot expose the server-supplied certificate chain."
        )
    raw_chain = getter()
    if not raw_chain or len(raw_chain) > _MAX_CHAIN_LENGTH:
        raise DiagnosticError(
            "The server supplied no certificates or an oversized chain."
        )
    chain = []
    total = 0
    for item in raw_chain:
        if isinstance(item, bytes):
            der = item
        else:
            pem = item.public_bytes()
            if isinstance(pem, bytes):
                pem = pem.decode("ascii")
            der = ssl.PEM_cert_to_DER_cert(pem)
        total += len(der)
        if total > _MAX_CHAIN_BYTES:
            raise DiagnosticError("The server supplied an oversized certificate chain.")
        chain.append(der)
    return chain


def observe_tls(
    hostname: str, address: str, deadline: float, port: int = 443
) -> tuple[list[bytes], dict]:
    """Capture certificates, including invalid ones, from one TLS handshake."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    # Deliberate: observation must succeed for expired/untrusted certificates.
    # Offline server-certificate validation is performed separately below.
    context.verify_mode = ssl.CERT_NONE  # nosec B501
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    address_family = (
        socket.AF_INET
        if ipaddress.ip_address(address).version == 4
        else socket.AF_INET6
    )
    with socket.socket(address_family, socket.SOCK_STREAM) as raw:
        raw.settimeout(_remaining(deadline))
        raw.connect((address, port))
        raw.settimeout(_remaining(deadline))
        with context.wrap_socket(raw, server_hostname=hostname) as connection:
            cipher = connection.cipher()
            return _socket_chain(connection), {
                "tls_version": connection.version(),
                "cipher": cipher[0] if cipher else None,
                "cipher_bits": cipher[2] if cipher else None,
            }


@lru_cache(maxsize=4)
def _load_trust_bundle(
    path: str, modified_ns: int
) -> tuple[Store, str, list[x509.Certificate]]:
    data = Path(path).read_bytes()
    if len(data) > 8 * 1024 * 1024:
        raise DiagnosticError("The configured trust bundle is too large.")
    roots = x509.load_pem_x509_certificates(data)
    return Store(roots), hashlib.sha256(data).hexdigest(), roots


def _extension(certificate: x509.Certificate, kind: type) -> Any:
    try:
        return certificate.extensions.get_extension_for_class(kind).value
    except x509.ExtensionNotFound:
        return None


def _text(value: object, maximum: int = 2048) -> str:
    text = str(value)
    return text[:maximum] + ("…" if len(text) > maximum else "")


def certificate_details(
    certificate: x509.Certificate, source: str, now: datetime
) -> dict:
    """Return JSON-safe, bounded certificate fields and PEM for local export."""
    public_key = certificate.public_key()
    if isinstance(public_key, rsa.RSAPublicKey):
        key = f"RSA {public_key.key_size} bits"
    elif isinstance(public_key, ec.EllipticCurvePublicKey):
        key = f"EC {public_key.curve.name} ({public_key.key_size} bits)"
    elif isinstance(public_key, ed25519.Ed25519PublicKey):
        key = "Ed25519"
    elif isinstance(public_key, ed448.Ed448PublicKey):
        key = "Ed448"
    else:
        key = type(public_key).__name__
    try:
        signature_hash = certificate.signature_hash_algorithm
        hash_name = signature_hash.name if signature_hash else None
    except UnsupportedAlgorithm:
        hash_name = "unsupported"

    san = _extension(certificate, x509.SubjectAlternativeName)
    names = list(san.get_values_for_type(x509.DNSName)) if san else []
    aia = _extension(certificate, x509.AuthorityInformationAccess)
    ocsp, issuers = [], []
    for item in aia or []:
        if isinstance(item.access_location, x509.UniformResourceIdentifier):
            if item.access_method == AuthorityInformationAccessOID.OCSP:
                ocsp.append(_text(item.access_location.value))
            elif item.access_method == AuthorityInformationAccessOID.CA_ISSUERS:
                issuers.append(_text(item.access_location.value))
    crl = _extension(certificate, x509.CRLDistributionPoints)
    crl_urls = [
        _text(name.value)
        for point in crl or []
        for name in point.full_name or []
        if isinstance(name, x509.UniformResourceIdentifier)
    ]
    scts = _extension(certificate, x509.PrecertificateSignedCertificateTimestamps)
    sct_observations = []
    for sct in list(scts or [])[:64]:
        timestamp = sct.timestamp
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=UTC)
        sct_observations.append(
            {
                "timestamp": timestamp.isoformat(),
                "log_id": sct.log_id.hex(),
                "signature_verified": False,
            }
        )
    constraints = _extension(certificate, x509.BasicConstraints)
    common_names = certificate.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    valid_from, valid_until = (
        certificate.not_valid_before_utc,
        certificate.not_valid_after_utc,
    )
    validity = (
        "not_yet_valid"
        if now < valid_from
        else "expired" if now > valid_until else "current"
    )
    remaining = valid_until - now
    expires_soon = validity == "current" and remaining <= timedelta(
        days=_EXPIRY_WARNING_DAYS
    )
    expires_in_days = max(0, math.ceil(remaining.total_seconds() / 86400))
    return {
        "subject": _text(certificate.subject.rfc4514_string()),
        "label": _text(
            common_names[0].value
            if common_names
            else certificate.subject.rfc4514_string()
        ),
        "issuer": _text(certificate.issuer.rfc4514_string()),
        "source": source,
        "is_ca": bool(constraints and constraints.ca),
        "self_issued": certificate.subject == certificate.issuer,
        "serial_number": format(certificate.serial_number, "x"),
        "sha256": certificate.fingerprint(hashes.SHA256()).hex(),
        "not_before": valid_from.isoformat(),
        "not_after": valid_until.isoformat(),
        "validity": validity,
        "expires_soon": expires_soon,
        "expires_in_days": expires_in_days,
        "public_key": key,
        "public_key_algorithm": (
            "RSA"
            if isinstance(public_key, rsa.RSAPublicKey)
            else "EC" if isinstance(public_key, ec.EllipticCurvePublicKey) else key
        ),
        "public_key_curve": (
            public_key.curve.name
            if isinstance(public_key, ec.EllipticCurvePublicKey)
            else None
        ),
        "signature_algorithm": certificate.signature_algorithm_oid.dotted_string,
        "signature_name": certificate.signature_algorithm_oid._name,
        "signature_hash": hash_name,
        "dns_names": [_text(name, 253) for name in names[:128]],
        "dns_names_truncated": len(names) > 128,
        "issuer_urls": issuers[:32],
        "ocsp_urls": ocsp[:32],
        "crl_urls": crl_urls[:32],
        "embedded_scts": sct_observations,
        "pem": certificate.public_bytes(serialization.Encoding.PEM).decode("ascii"),
    }


def _hostname_matches(certificate: x509.Certificate, hostname: str) -> bool:
    san = _extension(certificate, x509.SubjectAlternativeName)
    for value in san.get_values_for_type(x509.DNSName) if san else []:
        name = value.lower()
        if name == hostname:
            return True
        if (
            name.startswith("*.")
            and hostname.count(".") == name.count(".")
            and hostname.endswith(name[1:])
        ):
            return True
    return False


def _directly_issued_by(
    certificate: x509.Certificate, issuer: x509.Certificate
) -> bool:
    """Confirm issuer names and the signature, independently of path trust."""
    try:
        certificate.verify_directly_issued_by(issuer)
    except (InvalidSignature, UnsupportedAlgorithm, ValueError, TypeError):
        return False
    return True


def _chain_order_finding(certificates: list[x509.Certificate]) -> dict | None:
    """Follow the supplied leaf's issuers; flag only a confirmed misplaced issuer."""
    for index, certificate in enumerate(certificates[:-1]):
        if _directly_issued_by(certificate, certificate):
            break  # A self-signed root ends this chain; trailing extras are unused.
        if _directly_issued_by(certificate, certificates[index + 1]):
            continue
        for issuer_index, issuer in enumerate(certificates):
            if issuer_index != index and _directly_issued_by(certificate, issuer):
                return {
                    "severity": "warning",
                    "code": "chain_order",
                    "message": f"The server-supplied chain is out of issuer order: certificate {issuer_index + 1} directly issues certificate {index + 1}, but does not immediately follow it. Send the website certificate first, followed by each issuing intermediate; normally omit the root. Clients that rebuild the chain may still validate it, but stricter clients can fail.",
                }
        # A missing or unverifiable issuer is a validation issue. Do not inspect
        # unrelated trailing certificates as though they continue the leaf's chain.
        break
    return None


def analyze_chain(hostname: str, raw_chain: list[bytes], ca_bundle: str = "") -> dict:
    """Validate the observed leaf and supplied intermediates without network I/O."""
    if (
        not raw_chain
        or len(raw_chain) > _MAX_CHAIN_LENGTH
        or sum(map(len, raw_chain)) > _MAX_CHAIN_BYTES
    ):
        raise DiagnosticError("The certificate chain is empty or oversized.")
    now = datetime.now(UTC)
    certificates = [x509.load_der_x509_certificate(der) for der in raw_chain]
    path = Path(ca_bundle or certifi.where())
    try:
        store, bundle_hash, roots = _load_trust_bundle(
            str(path), path.stat().st_mtime_ns
        )
    except (OSError, ValueError) as exc:
        raise DiagnosticError(
            "The configured PEM trust bundle could not be loaded."
        ) from exc

    leaf = certificates[0]
    order_finding = _chain_order_finding(certificates)
    findings = [order_finding] if order_finding else []
    hostname_match = _hostname_matches(leaf, hostname)
    supplied = [certificate_details(cert, "server", now) for cert in certificates]
    if not hostname_match:
        findings.append(
            {
                "severity": "error",
                "message": "The certificate's DNS subject alternative names do not match the requested hostname.",
            }
        )
    for index, details in enumerate(supplied):
        if details["validity"] != "current":
            findings.append(
                {
                    "severity": "error" if index == 0 else "warning",
                    "message": f"Supplied certificate {index + 1} is {'expired' if details['validity'] == 'expired' else 'not yet valid'}. Path validation determines whether that certificate is needed.",
                }
            )
        if details["signature_hash"] in ("md5", "sha1"):
            findings.append(
                {
                    "severity": "warning",
                    "message": f"Supplied certificate {index + 1} uses the legacy {details['signature_hash'].upper()} signature hash.",
                }
            )
        if (
            details["public_key_algorithm"] == "RSA"
            and certificates[index].public_key().key_size < 2048
        ):
            findings.append(
                {
                    "severity": "warning",
                    "message": f"Supplied certificate {index + 1} has an RSA key smaller than 2048 bits.",
                }
            )

    verified_path = []
    validation_error = None
    try:
        verifier = (
            PolicyBuilder()
            .store(store)
            .time(now)
            .max_chain_depth(8)
            .build_server_verifier(x509.DNSName(hostname))
        )
        verified = verifier.verify(leaf, certificates[1:])
        server_fingerprints = {cert["sha256"] for cert in supplied}
        for index, certificate in enumerate(verified):
            details = certificate_details(certificate, "server", now)
            if (
                index == len(verified) - 1
                or details["sha256"] not in server_fingerprints
            ):
                details["source"] = "trust_store"
            verified_path.append(details)
    except VerificationError as exc:
        validation_error = _text(exc)
        findings.append(
            {
                "severity": "error",
                "message": "No trusted server-certificate path could be built under the checker's validation policy. Possible causes include a missing intermediate, an untrusted issuer, a hostname or date failure, or a certificate policy restriction.",
            }
        )
        known_issuers = {cert.subject for cert in certificates[1:]} | {
            root.subject for root in roots
        }
        if leaf.issuer not in known_issuers and leaf.subject != leaf.issuer:
            findings.append(
                {
                    "severity": "warning",
                    "message": "The leaf certificate's issuer is absent from both the supplied chain and the trust bundle. A missing intermediate is a likely cause; issuer names alone do not prove a valid chain.",
                }
            )
    expiry_notices = set()
    for details in supplied + verified_path:
        if details["expires_soon"] and details["sha256"] not in expiry_notices:
            expiry_notices.add(details["sha256"])
            days = details["expires_in_days"]
            when = (
                "today" if days == 0 else f"in {days} {'day' if days == 1 else 'days'}"
            )
            findings.append(
                {
                    "severity": "warning",
                    "code": "expires_soon",
                    "sha256": details["sha256"],
                    "message": f"Certificate {details['label']} expires {when}. Its dates are still valid; trust-path validation is assessed separately.",
                }
            )
    if any(cert["is_ca"] and cert["self_issued"] for cert in supplied[1:]):
        findings.append(
            {
                "severity": "info",
                "message": "The server included a self-issued CA certificate. Sending a root is normally unnecessary and does not make it trusted.",
            }
        )
    return {
        "checked_at": now.isoformat(),
        "hostname_match": hostname_match,
        "validation": {
            "status": "valid" if verified_path else "invalid",
            "error": validation_error,
        },
        "trust_store": {
            "label": (
                "Configured PEM trust bundle"
                if ca_bundle
                else f"Mozilla CA bundle (certifi {certifi.__version__})"
            ),
            "sha256": bundle_hash,
            "policy": "cryptography WebPKI server-certificate policy; maximum 8 intermediates",
        },
        "supplied_chain": supplied,
        "verified_path": verified_path,
        "findings": findings,
        "revocation": {"status": "not_checked"},
        "browser_trust": assess_browser_trust(supplied, verified_path, now),
    }


def inspect_certificate(
    hostname: str,
    family: str,
    timeout: float,
    ca_bundle: str = "",
    port: int = 443,
) -> dict:
    started = time.monotonic()
    deadline = started + timeout
    address = resolve_target(hostname, family, deadline)
    try:
        raw_chain, connection = observe_tls(hostname, address, deadline, port)
        result = analyze_chain(hostname, raw_chain, ca_bundle)
    except TimeoutError as exc:
        raise DiagnosticError("The TLS connection timed out.") from exc
    except ssl.SSLError as exc:
        raise DiagnosticError(
            "The TLS handshake failed. The checker requires TLS 1.2 or newer; no certificate report is available for this connection."
        ) from exc
    except OSError as exc:
        if family == "ipv6" and exc.errno in {
            errno.EAFNOSUPPORT,
            errno.EPROTONOSUPPORT,
            errno.EADDRNOTAVAIL,
        }:
            raise DiagnosticError(
                "This server cannot make an IPv6 connection. Choose IPv4. No certificate check was completed."
            ) from exc
        if exc.errno == errno.ENETUNREACH:
            suggestion = " Choose IPv4." if family == "ipv6" else ""
            raise DiagnosticError(
                f"The application server has no {family.upper()} route to this site.{suggestion} No certificate check was completed."
            ) from exc
        raise DiagnosticError(
            "The application server could not connect to this site's HTTPS service. No certificate check was completed."
        ) from exc
    except (
        ValueError,
        UnsupportedAlgorithm,
        x509.DuplicateExtension,
        x509.UnsupportedGeneralNameType,
    ) as exc:
        if isinstance(exc, DiagnosticError):
            raise
        raise DiagnosticError(
            "A certificate could not be parsed or uses an unsupported algorithm."
        ) from exc
    return {
        **result,
        "hostname": hostname,
        "address": address,
        "family": family,
        "port": port,
        "connection": connection,
        "duration_ms": round((time.monotonic() - started) * 1000),
    }
