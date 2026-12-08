"""Root identities and policy signals must never become compatibility claims."""

import copy
from datetime import UTC, datetime, timedelta

import pytest

from scripts.update_browser_trust_policies import parse_root_store
from whatismyip.browser_trust import assess_browser_trust

NOW = datetime(2026, 12, 7, tzinfo=UTC)
ROOT_ID = "a" * 64


@pytest.fixture(autouse=True)
def key_policy(monkeypatch):
    policy = {
        "schema_version": 1,
        "product": "Chrome",
        "source_url": "https://blog.google/security/test-policy/",
        "implementation_source_url": "https://chromium.googlesource.com/test-verifier",
        "statement_date": "2026-12-03",
        "reviewed_on": NOW.date().isoformat(),
        "planned_ca_deadline": "2027-03-15",
        "public_key_algorithm": "EC",
        "public_key_curve": "secp256r1",
        "scope": "Feature-gated CA-key policy; website keys are a recommendation.",
    }
    from whatismyip import browser_trust

    original_loader = browser_trust._load_inventory
    monkeypatch.setattr(
        browser_trust,
        "_load_inventory",
        lambda path, maximum: (
            policy
            if path.name == "chrome-ca-key-policy.json"
            else original_loader(path, maximum)
        ),
    )
    return policy


@pytest.fixture
def snapshot():
    return {
        "schema_version": 1,
        "product": "Chrome",
        "retrieved_at": NOW.isoformat(),
        "source_url": "https://chromium.googlesource.com/policy",
        "source_sha256": "b" * 64,
        "trust_anchors": [{"sha256": ROOT_ID, "label": "Test Root", "constraints": []}],
    }


def _path():
    return [
        {"sha256": "c" * 64, "label": "Website"},
        {"sha256": ROOT_ID, "label": "Test Root"},
    ]


def test_root_without_restriction_is_not_a_browser_pass(snapshot):
    result = assess_browser_trust(_path()[:1], _path(), NOW, snapshot)
    assert result["status"] == "no_match"
    assert "compatibility remains unverified" in result["summary"]
    assert result["matches"] == []


def test_restricted_exact_root_is_flagged_even_with_valid_chain(snapshot):
    snapshot["trust_anchors"][0]["constraints"] = [
        {
            "min_version": "153.0.8010.0",
            "sct_not_after": "2026-06-14T23:59:59+00:00",
            "raw": "sct_not_after_sec: 1781481599",
        }
    ]
    result = assess_browser_trust(_path()[:1], _path(), NOW, snapshot)
    assert result["status"] == "review_required"
    assert result["matches"][0]["in_validated_path"] is True
    assert result["matches"][0]["constraints"][0]["min_version"] == "153.0.8010.0"
    assert "does not establish" in result["matches"][0]["action"]


def test_same_name_with_another_fingerprint_is_not_a_root_match(snapshot):
    snapshot["trust_anchors"][0]["constraints"] = [{"raw": "restriction"}]
    path = [{"sha256": "d" * 64, "label": "Test Root"}]
    result = assess_browser_trust(path, path, NOW, snapshot)
    assert result["matches"][0]["kind"] == "anchor_not_in_snapshot"
    assert all(match["kind"] != "root_constraint" for match in result["matches"])


def test_restricted_supplied_certificate_is_not_called_the_selected_root(snapshot):
    snapshot["trust_anchors"][0]["constraints"] = [{"raw": "restriction"}]
    other = {"sha256": "d" * 64, "label": "Other Root", "constraints": []}
    snapshot["trust_anchors"].append(other)
    path = [{"sha256": "c" * 64, "label": "Website"}, other]
    result = assess_browser_trust(_path(), path, NOW, snapshot)
    assert result["status"] == "review_required"
    assert result["matches"][0]["in_validated_path"] is False


def test_unverified_scts_and_not_before_never_prove_an_exemption(snapshot):
    snapshot["trust_anchors"][0]["constraints"] = [
        {"sct_not_after": "2026-06-14T23:59:59+00:00", "raw": "restriction"}
    ]
    path = _path()
    path[0].update(
        {
            "not_before": "2025-01-01T00:00:00Z",
            "embedded_scts": [
                {"timestamp": "2025-01-01T00:00:00Z", "signature_verified": False}
            ],
        }
    )
    assert (
        assess_browser_trust(path, path, NOW, snapshot)["status"] == "review_required"
    )


@pytest.mark.parametrize("age", [timedelta(days=31), timedelta(days=-1)])
def test_stale_or_future_snapshot_is_unknown_without_a_match(snapshot, age):
    snapshot["retrieved_at"] = (NOW - age).isoformat()
    result = assess_browser_trust(_path(), _path(), NOW, snapshot)
    assert result["status"] == "unknown"
    assert result["source"]["stale"] is True


def test_missing_path_is_unknown(snapshot):
    assert assess_browser_trust([], [], NOW, snapshot)["status"] == "unknown"


def test_invalid_snapshot_does_not_break_certificate_report(snapshot):
    invalid = copy.deepcopy(snapshot)
    del invalid["trust_anchors"]
    result = assess_browser_trust(_path(), _path(), NOW, invalid)
    assert result["status"] == "unknown"
    assert result["source"] is None


def test_parser_preserves_version_alternatives_and_sct_cutoff():
    source = (
        '''# CN=Test Root
trust_anchors {
  sha256_hex: "'''
        + ROOT_ID
        + """"
  constraints: {
    sct_not_after_sec: 1781481599
    min_version: "153.0.8010.0"
  }
  constraints: { max_version_exclusive: "153.0.8010.0" }
}
"""
    )
    roots = parse_root_store(source)
    assert roots[0]["label"] == "CN=Test Root"
    assert roots[0]["sha256"] == ROOT_ID
    assert len(roots[0]["constraints"]) == 2
    assert roots[0]["constraints"][0]["sct_not_after"] == "2026-06-14T23:59:59+00:00"
    assert roots[0]["constraints"][1]["max_version_exclusive"] == "153.0.8010.0"


def test_parser_ignores_messages_in_comments_and_keeps_unknown_constraints():
    source = (
        '# trust_anchors { invalid }\n# CN=Test Root\ntrust_anchors { sha256_hex: "'
        + ROOT_ID
        + '" constraints { future_rule: true } }'
    )
    roots = parse_root_store(source)
    assert len(roots) == 1
    assert "future_rule: true" in roots[0]["constraints"][0]["raw"]


@pytest.mark.parametrize(
    "source", ["", "trust_anchors {", 'trust_anchors { sha256_hex: "bad" }']
)
def test_parser_rejects_incomplete_inventory(source):
    with pytest.raises(ValueError):
        parse_root_store(source)


@pytest.fixture
def notices():
    return {
        "schema_version": 1,
        "notices": [
            {
                "title": "Test CA transition",
                "source_kind": "Issuer-reported notice",
                "source_url": "https://issuer.example.org/notice",
                "statement_date": "2026-11-05",
                "reviewed_on": "2026-12-07",
                "summary": "This notice does not establish certificate revocation or key compromise.",
                "action": "Review the supported chain with your certificate service.",
                "product_statements": [
                    {
                        "product": "Test browser",
                        "date": "2026-11-16",
                        "criterion": "Issuer-reported cutoff",
                        "detail": "Review product-specific evidence.",
                    }
                ],
                "certificate_identities": [
                    {
                        "label": "Test Intermediate",
                        "sha256": ROOT_ID,
                        "source_url": "https://issuer.example.org/ca.crt",
                    }
                ],
            }
        ],
    }


def test_notice_matches_supplied_intermediate_without_a_trusted_path(snapshot, notices):
    result = assess_browser_trust(
        [{"sha256": ROOT_ID, "label": "Test Intermediate"}], [], NOW, snapshot, notices
    )
    assert result["status"] == "review_required"
    notice = result["matches"][0]
    assert notice["kind"] == "ca_transition_notice"
    assert notice["in_validated_path"] is False
    assert notice["notice"]["source_kind"] == "Issuer-reported notice"
    assert "does not establish" in notice["action"]


def test_notice_survives_unavailable_chrome_policy(snapshot, notices):
    del snapshot["trust_anchors"]
    result = assess_browser_trust([{"sha256": ROOT_ID}], [], NOW, snapshot, notices)
    assert result["status"] == "review_required"
    assert result["source"] is None
    assert result["matches"][0]["kind"] == "ca_transition_notice"


def test_notice_does_not_match_a_similar_certificate_name(snapshot, notices):
    result = assess_browser_trust(
        [{"sha256": "d" * 64, "label": "Test Intermediate"}], [], NOW, snapshot, notices
    )
    assert result["status"] == "unknown"
    assert result["matches"] == []


def test_notice_flags_stale_evidence_without_hiding_the_match(snapshot, notices):
    notices["notices"][0]["reviewed_on"] = "2026-10-01"
    result = assess_browser_trust(_path(), _path(), NOW, snapshot, notices)
    assert result["matches"][0]["notice"]["stale"] is True


def test_invalid_notice_inventory_is_reported_unavailable(snapshot):
    result = assess_browser_trust(_path(), _path(), NOW, snapshot, {"notices": [{}]})
    assert result["ca_notice_status"] == "unavailable"
    assert result["status"] == "no_match"


@pytest.mark.parametrize(
    "fingerprint",
    [
        "cef71e70b7c29addf6c30cd19e614b38fd5f02a435a0eeddd0087e183d101a51",
        "9b913476eab476e21e0887dbcde44345d1359d28116b83b7cd3e87bd807ebf68",
        "ba02f2f97ba481d19ed4906bab5602a9ce1cce5d1f362eb5ec4f9d828ef09ffc",
    ],
)
def test_published_emsign_ca_identities_match_the_curated_notice(snapshot, fingerprint):
    # Public CA identity only; no campus leaf certificate or deployment mapping.
    result = assess_browser_trust([{"sha256": fingerprint}], [], NOW, snapshot)
    assert result["status"] == "review_required"
    match = result["matches"][0]
    assert match["notice"]["statement_date"] == "2026-11-05"
    assert [
        statement["date"] for statement in match["notice"]["product_statements"]
    ] == ["2026-11-16", "2026-11-30"]


def _future_rule():
    return [
        {
            "sct_not_after_sec": 1820966399,
            "sct_not_after": "2027-09-14T23:59:59+00:00",
            "min_version": "153.0.8010.0",
            "raw": 'sct_not_after_sec: 1820966399\nmin_version: "153.0.8010.0"',
        },
        {
            "max_version_exclusive": "153.0.8010.0",
            "raw": 'max_version_exclusive: "153.0.8010.0"',
        },
    ]


def test_future_rule_is_planning_information_not_current_failure(snapshot):
    snapshot["trust_anchors"][0]["constraints"] = _future_rule()
    path = _path()
    path[0]["not_after"] = "2027-04-25T23:59:59+00:00"
    result = assess_browser_trust(path, path, NOW, snapshot)
    assert result["status"] == "upcoming_change"
    assert "not an established current browser failure" in result["summary"]
    match = result["matches"][0]
    assert match["future_cutoff"] is True
    assert match["certificate_expiry_before_cutoff"] is True
    assert "expires before" in match["explanation"]


def test_future_rule_keeps_policy_match_without_claiming_sct_exemption(snapshot):
    snapshot["trust_anchors"][0]["constraints"] = _future_rule()
    path = _path()
    path[0]["embedded_scts"] = [
        {"timestamp": "2026-10-09T00:00:00Z", "signature_verified": False}
    ]
    result = assess_browser_trust(path, path, NOW, snapshot)
    assert result["status"] == "upcoming_change"
    assert len(result["matches"]) == 1
    assert result["matches"][0]["certificate_expiry_before_cutoff"] is None


@pytest.mark.parametrize(
    "extra_rule",
    [
        {"raw": 'permitted_dns_names: "restricted.example.org"'},
        {"raw": "sct_all_after_sec: 1820966399", "sct_all_after_sec": 1820966399},
        {"raw": "sct_not_after_sec: 1765065600", "sct_not_after_sec": 1765065600},
    ],
)
def test_unknown_or_present_constraints_prevent_future_only_status(
    snapshot, extra_rule
):
    snapshot["trust_anchors"][0]["constraints"] = [*_future_rule(), extra_rule]
    assert (
        assess_browser_trust(_path(), _path(), NOW, snapshot)["status"]
        == "review_required"
    )


def test_stale_future_rule_remains_a_review_item(snapshot):
    snapshot["trust_anchors"][0]["constraints"] = _future_rule()
    snapshot["retrieved_at"] = "2026-10-01T00:00:00+00:00"
    assert (
        assess_browser_trust(_path(), _path(), NOW, snapshot)["status"]
        == "review_required"
    )


def test_certificate_lasting_past_future_cutoff_does_not_get_before_expiry_note(
    snapshot,
):
    snapshot["trust_anchors"][0]["constraints"] = _future_rule()
    path = _path()
    path[0]["not_after"] = "2028-01-01T00:00:00+00:00"
    result = assess_browser_trust(path, path, NOW, snapshot)
    assert result["status"] == "upcoming_change"
    assert result["matches"][0]["certificate_expiry_before_cutoff"] is False
    assert "expires before" not in result["matches"][0]["explanation"]


def _key_path():
    path = _path()
    path[0].update(is_ca=False, public_key_algorithm="EC", public_key_curve="secp256r1")
    path[-1].update(is_ca=True, public_key_algorithm="EC", public_key_curve="secp384r1")
    return path


@pytest.mark.parametrize("ca_algorithm,ca_curve", [("EC", "secp384r1"), ("RSA", None)])
def test_p256_website_key_is_only_a_recommendation(snapshot, ca_algorithm, ca_curve):
    path = _key_path()
    path[-1].update(public_key_algorithm=ca_algorithm, public_key_curve=ca_curve)
    result = assess_browser_trust(path, path, NOW, snapshot)
    assert result["status"] == "no_match"
    assert result["matches"] == []
    recommendation = result["recommendations"][0]
    assert recommendation["kind"] == "server_key_recommendation"
    assert recommendation["sha256"] == path[0]["sha256"]
    assert "leaf key alone does not match" in recommendation["explanation"]


@pytest.mark.parametrize("role", ["intermediate", "root"])
def test_p256_ca_matches_even_with_unrestricted_root(snapshot, role):
    path = _key_path()
    if role == "intermediate":
        path.insert(
            1,
            {
                "sha256": "d" * 64,
                "label": "Test Intermediate",
                "is_ca": True,
                "public_key_algorithm": "EC",
                "public_key_curve": "secp256r1",
            },
        )
    else:
        path[-1]["public_key_curve"] = "secp256r1"
    result = assess_browser_trust(path, path, NOW, snapshot)
    assert result["status"] == "upcoming_change"
    assert len(result["matches"]) == 1
    match = result["matches"][0]
    assert match["kind"] == "ca_key_algorithm"
    assert match["in_validated_path"] is True
    assert match["upcoming"] is True
    assert match["key_policy"]["planned_ca_deadline"] == "2027-03-15"
    assert match["key_policy"]["implementation_url"].endswith("test-verifier")


def test_curve_matching_does_not_use_signature_or_display_text(snapshot):
    path = _key_path()
    path[-1].update(public_key="EC secp256r1", signature_name="ecdsa-with-SHA256")
    assert assess_browser_trust(path, path, NOW, snapshot)["matches"] == []


def test_supplied_unused_p256_ca_keeps_path_scope(snapshot):
    path = _key_path()
    extra = {
        "sha256": "d" * 64,
        "is_ca": True,
        "public_key_algorithm": "EC",
        "public_key_curve": "secp256r1",
    }
    result = assess_browser_trust([*path, extra], path, NOW, snapshot)
    assert result["matches"][0]["kind"] == "ca_key_algorithm"
    assert result["matches"][0]["in_validated_path"] is False


@pytest.mark.parametrize(
    "deadline,upcoming",
    [("2026-12-07", False), ("2026-12-06", False), ("2026-12-08", True)],
)
def test_ca_key_policy_deadline_classification(
    snapshot, key_policy, deadline, upcoming
):
    path = _key_path()
    path[-1]["public_key_curve"] = "secp256r1"
    key_policy["planned_ca_deadline"] = deadline
    result = assess_browser_trust(path, path, NOW, snapshot)
    assert result["matches"][0]["upcoming"] is upcoming
    assert result["status"] == ("upcoming_change" if upcoming else "review_required")


@pytest.mark.parametrize("reviewed", ["2026-10-01", "2026-12-08"])
def test_stale_key_policy_prevents_positive_empty_check(snapshot, key_policy, reviewed):
    key_policy["reviewed_on"] = reviewed
    result = assess_browser_trust(_key_path(), _key_path(), NOW, snapshot)
    assert result["status"] == "unknown"
    assert result["ca_key_policy_source"]["stale"] is True


def test_unavailable_key_policy_does_not_claim_no_restriction(snapshot):
    path = _key_path()
    result = assess_browser_trust(path, path, NOW, snapshot, key_policy={})
    assert result["status"] == "unknown"
    assert result["ca_key_policy_status"] == "unavailable"
    assert result["ca_key_policy_source"] is None


def test_stale_key_policy_keeps_matching_ca_visible(snapshot, key_policy):
    path = _key_path()
    path[-1]["public_key_curve"] = "secp256r1"
    key_policy["reviewed_on"] = "2026-10-01"
    result = assess_browser_trust(path, path, NOW, snapshot)
    assert result["status"] == "review_required"
    assert result["matches"][0]["key_policy"]["stale"] is True


def test_website_recommendation_preserves_root_restriction_status(snapshot):
    snapshot["trust_anchors"][0]["constraints"] = [{"raw": "future_rule: true"}]
    path = _key_path()
    result = assess_browser_trust(path, path, NOW, snapshot)
    assert result["status"] == "review_required"
    assert result["matches"][0]["kind"] == "root_constraint"
    assert result["recommendations"][0]["kind"] == "server_key_recommendation"


@pytest.mark.parametrize("content", [None, "{", "[]", " " * (512 * 1024 + 1)])
def test_missing_or_invalid_policy_file_keeps_certificate_report_available(
    monkeypatch, tmp_path, content
):
    from whatismyip import browser_trust

    policy_file = tmp_path / "chrome.json"
    if content is not None:
        policy_file.write_text(content)
    monkeypatch.setattr(browser_trust, "_SNAPSHOT", policy_file)
    result = assess_browser_trust(_path(), _path(), NOW)
    assert result["status"] == "unknown"
    assert result["source"] is None
    assert result["matches"] == []
