"""Advisory browser-policy signals, distinct from cryptographic validation."""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path

_SNAPSHOT = Path(__file__).parent / "trust_policy_data" / "chrome.json"
_CA_NOTICES = Path(__file__).parent / "trust_policy_data" / "ca-notices.json"
_CA_KEY_POLICY = (
    Path(__file__).parent / "trust_policy_data" / "chrome-ca-key-policy.json"
)


@lru_cache(maxsize=12)
def _read_inventory(path: str, modified_ns: int, maximum: int) -> dict:
    """Cache bounded local policy files by their modification time."""
    with open(path, "rb") as stream:
        content = stream.read(maximum + 1)
    if len(content) > maximum:
        raise ValueError("Policy inventory is too large.")
    return json.loads(content)


def _load_inventory(path: Path, maximum: int) -> dict:
    return _read_inventory(str(path), path.stat().st_mtime_ns, maximum)


def _match_key_policy(
    certificates: dict, leaf: dict, path_ids: set, now: datetime, policy: dict | None
) -> tuple[list, list, dict | None, str]:
    """Keep CA-key enforcement distinct from a website-key recommendation."""
    try:
        data = (
            policy if policy is not None else _load_inventory(_CA_KEY_POLICY, 16 * 1024)
        )
        if data["schema_version"] != 1 or data["product"] != "Chrome":
            raise ValueError("Unknown CA-key policy schema.")
        reviewed = date.fromisoformat(data["reviewed_on"])
        deadline = date.fromisoformat(data["planned_ca_deadline"])
        source = {
            "url": data["source_url"],
            "implementation_url": data.get("implementation_source_url", ""),
            "statement_date": data["statement_date"],
            "reviewed_on": data["reviewed_on"],
            "planned_ca_deadline": data["planned_ca_deadline"],
            "scope": data["scope"],
            "stale": (now.date() - reviewed).days > 30 or reviewed > now.date(),
        }

        def uses_key(certificate):
            return (
                certificate.get("public_key_algorithm") == data["public_key_algorithm"]
                and certificate.get("public_key_curve") == data["public_key_curve"]
            )

        matches = []
        for fingerprint, certificate in certificates.items():
            if certificate.get("is_ca") and uses_key(certificate):
                matches.append(
                    {
                        "kind": "ca_key_algorithm",
                        "certificate": certificate.get(
                            "label", certificate.get("subject", "CA certificate")
                        ),
                        "sha256": fingerprint,
                        "in_validated_path": fingerprint in path_ids,
                        "constraints": [],
                        "upcoming": deadline > now.date(),
                        "key_policy": source,
                        "explanation": "This CA uses ECDSA P-256 (secp256r1), which Google's plan targets in intermediate and root CA keys. Private or managed trust can differ.",
                        "action": "Ask your certificate provider for a chain without P-256 CA keys. Changing only the website key does not replace its CA chain.",
                    }
                )
        recommendations = []
        if leaf and not leaf.get("is_ca") and uses_key(leaf):
            recommendations.append(
                {
                    "kind": "server_key_recommendation",
                    "certificate": leaf.get(
                        "label", leaf.get("subject", "Website certificate")
                    ),
                    "sha256": leaf["sha256"],
                    "in_validated_path": leaf["sha256"] in path_ids,
                    "constraints": [],
                    "key_policy": source,
                    "explanation": "Google recommends migrating this website's P-256 key. This leaf key alone does not match the planned CA-key cutoff.",
                    "action": "Discuss a website-key migration with your certificate provider.",
                }
            )
        return matches, recommendations, source, "checked"
    except (OSError, ValueError, KeyError, TypeError):
        return [], [], None, "unavailable"


def _match_notices(
    certificates: dict, path_ids: set, now: datetime, inventory: dict | None
) -> tuple[list, str]:
    try:
        data = (
            inventory
            if inventory is not None
            else _load_inventory(_CA_NOTICES, 128 * 1024)
        )
        if data["schema_version"] != 1 or len(data["notices"]) > 128:
            raise ValueError("Unknown CA notice inventory.")
        matches = []
        for notice in data["notices"]:
            reviewed = date.fromisoformat(notice["reviewed_on"])
            identities = notice["certificate_identities"]
            if len(identities) > 32 or any(
                not re.fullmatch(r"[a-f0-9]{64}", identity["sha256"])
                for identity in identities
            ):
                raise ValueError("Invalid CA notice identities.")
            for identity in identities:
                fingerprint = identity["sha256"]
                if fingerprint not in certificates:
                    continue
                matches.append(
                    {
                        "kind": "ca_transition_notice",
                        "certificate": identity["label"],
                        "sha256": fingerprint,
                        "in_validated_path": fingerprint in path_ids,
                        "constraints": [],
                        "action": notice["summary"] + " " + notice["action"],
                        "notice": {
                            "title": notice["title"],
                            "source_kind": notice["source_kind"],
                            "source_url": notice["source_url"],
                            "statement_date": notice["statement_date"],
                            "reviewed_on": notice["reviewed_on"],
                            "stale": (now.date() - reviewed).days > 30
                            or reviewed > now.date(),
                            "identity_source_url": identity["source_url"],
                            "product_statements": notice["product_statements"],
                        },
                    }
                )
        return matches, "checked"
    except (OSError, ValueError, KeyError, TypeError):
        return [], "unavailable"


def _root_policy_context(constraints: list[dict], leaf: dict, now: datetime) -> dict:
    """Describe future SCT cutoffs without treating unverified SCTs as proof.

    Version-only branches are alternatives that impose no SCT cutoff. Unknown
    fields prevent the future-only classification rather than hiding a possible
    present restriction.
    """
    context = {
        "future_cutoff": False,
        "earliest_sct_cutoff": None,
        "certificate_expiry_before_cutoff": None,
        "explanation": "This root has a published Chrome constraint. Its effect depends on Chrome's version, selected path, and verified policy evidence.",
    }
    allowed_fields = {"min_version", "max_version_exclusive", "sct_not_after_sec"}
    cutoffs = []
    try:
        for constraint in constraints:
            fields = set(re.findall(r"\b(\w+)\s*:", constraint.get("raw", "")))
            if not fields or not fields <= allowed_fields:
                return context
            if "sct_not_after_sec" in fields:
                cutoffs.append(
                    datetime.fromtimestamp(constraint["sct_not_after_sec"], UTC)
                )
        if not cutoffs:
            return context
        earliest = min(cutoffs)
        context["earliest_sct_cutoff"] = earliest.isoformat()
        context["future_cutoff"] = earliest > now
        if leaf.get("not_after"):
            expiry = datetime.fromisoformat(leaf["not_after"])
            context["certificate_expiry_before_cutoff"] = expiry <= earliest
        if context["future_cutoff"]:
            context["explanation"] = (
                "The future SCT cutoffs limit qualifying Certificate Transparency timestamps for certificates using this root. A renewal may need a different trust path; the cutoffs do not indicate CA compromise or root expiration."
            )
            if context["certificate_expiry_before_cutoff"]:
                context[
                    "explanation"
                ] += " The current website certificate expires before the earliest cutoff; review the chain used at renewal."
        return context
    except (ValueError, TypeError, KeyError, OverflowError):
        return context


def assess_browser_trust(
    supplied: list[dict],
    path: list[dict],
    now: datetime,
    snapshot: dict | None = None,
    notices: dict | None = None,
    key_policy: dict | None = None,
) -> dict:
    """Flag exact identities without asserting Chrome's actual selected path.

    Embedded SCT timestamps are unsigned observations here. Neither the leaf's
    NotBefore date nor unverified SCTs can establish a Chrome cutoff exemption.
    """
    certificates = {cert["sha256"]: cert for cert in supplied}
    certificates.update({cert["sha256"]: cert for cert in path})
    path_ids = {cert["sha256"] for cert in path}
    leaf = path[0] if path else supplied[0] if supplied else {}
    notice_matches, notice_status = _match_notices(certificates, path_ids, now, notices)
    key_matches, recommendations, key_source, key_status = _match_key_policy(
        certificates, leaf, path_ids, now, key_policy
    )
    known_matches = [*notice_matches, *key_matches]
    baseline = {
        "status": "unknown",
        "summary": "Browser trust impact could not be assessed.",
        "matches": known_matches,
        "recommendations": recommendations,
        "ca_key_policy_source": key_source,
        "ca_key_policy_status": key_status,
        "ca_notice_status": notice_status,
        "source": None,
        "other_products": "Firefox, Safari, Edge, Windows, and enterprise trust policies are not assessed.",
        "limits": "Checks dated Chrome root rules and Google's announced CA-key policy for the observed certificates and one offline path. Issuer notices do not establish revocation or key compromise. SCT signatures, browser path building, rollout, and enterprise overrides remain unverified.",
    }
    if known_matches:
        baseline.update(
            status="review_required",
            summary="A matching CA notice or key policy needs review; Chrome root-policy assessment is unavailable.",
        )
    try:
        data = (
            snapshot if snapshot is not None else _load_inventory(_SNAPSHOT, 512 * 1024)
        )
        if data["schema_version"] != 1 or data["product"] != "Chrome":
            raise ValueError("Unknown policy snapshot schema.")
        anchors = data["trust_anchors"]
        if not isinstance(anchors, list) or not anchors or len(anchors) > 1000:
            raise ValueError("Incomplete policy snapshot.")
        retrieved = datetime.fromisoformat(data["retrieved_at"])
        if retrieved.tzinfo is None:
            raise ValueError("Snapshot date is missing its timezone.")
        roots = {item["sha256"]: item for item in anchors}
        source = {
            "url": data["source_url"],
            "retrieved_at": data["retrieved_at"],
            "sha256": data["source_sha256"],
            "stale": (now - retrieved).total_seconds() > 30 * 86400 or retrieved > now,
        }
        matches = list(known_matches)
        for fingerprint, certificate in certificates.items():
            root = roots.get(fingerprint)
            if root and root["constraints"]:
                matches.append(
                    {
                        "kind": "root_constraint",
                        "certificate": root["label"],
                        "sha256": fingerprint,
                        "in_validated_path": fingerprint in path_ids,
                        "constraints": root["constraints"],
                        **_root_policy_context(root["constraints"], leaf, now),
                        "action": "Review the version and SCT rules below with your certificate provider before renewal. This match does not establish that the certificate will fail in Chrome.",
                    }
                )
        if path and path[-1]["sha256"] not in roots:
            matches.append(
                {
                    "kind": "anchor_not_in_snapshot",
                    "certificate": path[-1]["label"],
                    "sha256": path[-1]["sha256"],
                    "in_validated_path": True,
                    "constraints": [],
                    "action": "The selected trust anchor is absent from the Chrome root snapshot. Check with your provider for a supported alternative chain or a managed-device trust requirement.",
                }
            )
        if (
            matches
            and not source["stale"]
            and key_source
            and not key_source["stale"]
            and all(
                (match["kind"] == "root_constraint" and match.get("future_cutoff"))
                or (match["kind"] == "ca_key_algorithm" and match.get("upcoming"))
                for match in matches
            )
        ):
            status, summary = (
                "upcoming_change",
                "A matched CA has an upcoming Chrome policy change. This is planning information, not an established current browser failure.",
            )
        elif matches:
            status, summary = (
                "review_required",
                "A CA transition notice, browser trust change, or root-store difference needs review.",
            )
        elif not path:
            status, summary = (
                "unknown",
                "No validated path is available to assess its trust anchor.",
            )
        elif key_status != "checked":
            status, summary = (
                "unknown",
                "Chrome CA-key policy evidence is unavailable; the checked root data alone cannot establish impact.",
            )
        elif source["stale"] or key_source["stale"]:
            status, summary = (
                "unknown",
                "The policy snapshot needs refreshing before impact can be assessed.",
            )
        else:
            status, summary = (
                "no_match",
                "No matching restriction was found in the checked Chrome root and CA-key policies for this path. Browser compatibility remains unverified.",
            )
        return {
            **baseline,
            "status": status,
            "summary": summary,
            "matches": matches,
            "source": source,
        }
    except (OSError, ValueError, KeyError, TypeError):
        return baseline
