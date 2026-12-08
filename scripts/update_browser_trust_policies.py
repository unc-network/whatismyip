"""Refresh a generic, public Chrome root-policy snapshot; never inspect sites."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import requests

SOURCE_URL = "https://chromium.googlesource.com/chromium/src/+/main/net/data/ssl/chrome_root_store/root_store.textproto"
DEFAULT_OUTPUT = (
    Path(__file__).resolve().parents[1]
    / "whatismyip"
    / "trust_policy_data"
    / "chrome.json"
)


def _blocks(text: str, name: str):
    """Read named message blocks, counting braces outside strings and comments."""
    messages = re.compile(
        r'"(?:\\.|[^"\\])*"|#[^\n]*|' + rf"\b{re.escape(name)}\s*:?\s*\{{"
    )
    tokens = re.compile(r'"(?:\\.|[^"\\])*"|#[^\n]*|[{}]')
    offset = 0
    for match in messages.finditer(text):
        if match.start() < offset or match.group().startswith(('"', "#")):
            continue
        depth = 1
        for token in tokens.finditer(text, match.end()):
            if token.group() == "{":
                depth += 1
            elif token.group() == "}":
                depth -= 1
            if depth == 0:
                yield text[match.end() : token.start()], match.start()
                offset = token.end()
                break
        else:
            raise ValueError("Unterminated root-store message.")


def parse_root_store(text: str) -> list[dict]:
    """Retain all root identities and raw constraints, including version gates.

    This is an advisory inventory, not a reimplementation of Chrome validation.
    Additional fields are retained as raw text so new policies are not silently
    converted into a compatibility claim.
    """
    anchors = []
    seen = set()
    for block, start in _blocks(text, "trust_anchors"):
        fingerprint = re.search(r'\bsha256_hex:\s*"([a-fA-F0-9]{64})"', block)
        if not fingerprint:
            raise ValueError("Root-store anchor lacks a SHA-256 identity.")
        fingerprint = fingerprint.group(1).lower()
        if fingerprint in seen:
            raise ValueError("Duplicate root-store anchor identity.")
        seen.add(fingerprint)
        preceding = text[:start].splitlines()
        comments = []
        for line in reversed(preceding):
            if not line.strip():
                if comments:
                    break
                continue
            if not line.startswith("#"):
                break
            comments.append(line.lstrip("# ").strip('"'))
        label = next(
            (line for line in reversed(comments) if line.startswith("CN=")), fingerprint
        )
        constraints = []
        for constraint, _ in _blocks(block, "constraints"):
            item = {"raw": constraint.strip()}
            for key in ("min_version", "max_version_exclusive"):
                value = re.search(rf'\b{key}:\s*"([0-9.]+)"', constraint)
                if value:
                    item[key] = value.group(1)
            for key in ("sct_not_after_sec", "sct_all_after_sec"):
                value = re.search(rf"\b{key}:\s*(\d+)", constraint)
                if value:
                    seconds = int(value.group(1))
                    item[key] = seconds
                    item[key.removesuffix("_sec")] = datetime.fromtimestamp(
                        seconds, UTC
                    ).isoformat()
            constraints.append(item)
        anchors.append(
            {"sha256": fingerprint, "label": label, "constraints": constraints}
        )
    if not anchors or len(anchors) > 1000:
        raise ValueError("Root-store anchor count is invalid.")
    return anchors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        help="Read an already downloaded textproto for offline regeneration.",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.input:
        source = args.input.read_bytes()
        retrieved_at = datetime.fromtimestamp(args.input.stat().st_mtime, UTC)
    else:
        response = requests.get(SOURCE_URL + "?format=TEXT", timeout=(5, 20))
        response.raise_for_status()
        source = base64.b64decode(response.content, validate=True)
        retrieved_at = datetime.now(UTC)
    if len(source) > 2 * 1024 * 1024:
        raise ValueError("Root-store source exceeds the size limit.")
    snapshot = {
        "schema_version": 1,
        "product": "Chrome",
        "source_url": SOURCE_URL,
        "retrieved_at": retrieved_at.isoformat(),
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "scope": "Published upstream root membership and constraints; not a browser compatibility test or a complete distrust history.",
        "trust_anchors": parse_root_store(source.decode("utf-8")),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(snapshot, indent=2) + "\n")
    restricted = sum(
        bool(anchor["constraints"]) for anchor in snapshot["trust_anchors"]
    )
    print(
        f"Wrote {len(snapshot['trust_anchors'])} public root identities ({restricted} with constraints) to {args.output}."
    )


if __name__ == "__main__":
    main()
