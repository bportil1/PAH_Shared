#!/usr/bin/env python3
"""P5-20 loopback-only HTTP smoke probe and manual browser gate register.

Only explicit GETs to numeric loopback IPs; no redirects or proxies. No app
startups or automatic sessions. A successful probe is NOT browser acceptance.
"""
from __future__ import annotations
import argparse
import http.client
import ipaddress
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

SCHEMA = "pah.p5-20-hosted-smoke@1"
REPORT = "pah.p5-20-hosted-smoke-report@1"
MAX_RESPONSE = 262144
MAX_PROBES = 32
MANUAL_GATES = (
    "pah_host_and_standalone_startup",
    "workspace_switch_and_project_isolation",
    "pypique_sat_finding_to_source_preview",
    "code_analyzer_source_inspection_no_edit",
    "hsqa_scientific_plot_render_and_fallback",
    "pypique_mi_and_probabilistic_graph_read_only",
    "ml_lab_xml_preview_catalog_and_legacy_extraction",
    "shared_plot_graph_hierarchy_accessibility",
    "job_observation_and_cancel_semantics",
    "deferred_modules_smoke",
)

class NoProbe(Exception):
    pass


def validate_url(value):
    if not isinstance(value, str) or len(value) > 1024:
        raise ValueError("invalid URL")
    parts = urlsplit(value)
    if parts.scheme != "http" or not parts.hostname or parts.username or parts.password or parts.fragment:
        raise ValueError("only anonymous loopback HTTP allowed")
    try:
        address = ipaddress.ip_address(parts.hostname)
        port = parts.port
    except ValueError as exc:
        raise ValueError("numeric loopback host and valid port required") from exc
    if not address.is_loopback or parts.hostname not in ("127.0.0.1", "::1"):
        raise ValueError("only 127.0.0.1 or ::1 permitted")
    if not port or not (1 <= port <= 65535):
        raise ValueError("explicit port required")
    if not parts.path.startswith("/") or "\\" in parts.path or ".." in parts.path.split("/"):
        raise ValueError("invalid path")
    return parts.hostname, port, (parts.path or "/") + (("?" + parts.query) if parts.query else "")


def _probe(url, expected_status, content_type):
    host, port, path = validate_url(url)
    # http.client never consults HTTP_PROXY and does not follow redirects.
    conn = http.client.HTTPConnection(host, port, timeout=3)
    try:
        conn.request("GET", path, headers={"Accept": "text/html,application/json", "Connection": "close"})
        response = conn.getresponse()
        status = response.status
        actual_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
        body = response.read(MAX_RESPONSE + 1)
        oversized = len(body) > MAX_RESPONSE
        if 300 <= status <= 399:
            return "FAIL", "redirect refused"
        if oversized:
            return "FAIL", "response exceeds bound"
        if status != expected_status:
            return "FAIL", "unexpected HTTP status"
        if content_type and actual_type != content_type:
            return "FAIL", "unexpected content type"
        return "HTTP_PASS_BROWSER_UNVERIFIED", ""
    except (OSError, http.client.HTTPException, TimeoutError) as exc:
        return "UNVERIFIED", type(exc).__name__
    finally:
        conn.close()


def inspect_manifest(manifest, *, probe=False):
    report = {"schema": REPORT, "status": "FAIL", "probes": [],
              "browser_gates": {gate: "UNVERIFIED" for gate in MANUAL_GATES},
              "hosted_browser_acceptance": "UNVERIFIED", "legacy_retirement_authorized": False,
              "issues": []}
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
        report["issues"].append("invalid manifest schema")
        return report
    checks = manifest.get("checks")
    if not isinstance(checks, list) or not 1 <= len(checks) <= MAX_PROBES:
        report["issues"].append("checks must contain 1 to 32 probes")
        return report
    seen = set()
    for item in checks:
        entry = {"id": None, "status": "FAIL"}
        report["probes"].append(entry)
        try:
            if not isinstance(item, dict):
                raise ValueError("probe must be object")
            name, url = item.get("id"), item.get("url")
            if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name) or name in seen:
                raise ValueError("invalid or duplicate probe id")
            seen.add(name)
            entry["id"] = name
            # Validate everything before any probe executes, including when probe=False.
            validate_url(url)
            expected = item.get("expected_status", 200)
            mime = item.get("content_type", "")
            if type(expected) is not int or not 200 <= expected <= 299:
                raise ValueError("expected_status must be 2xx integer")
            if not isinstance(mime, str) or mime not in ("", "text/html", "application/json", "text/plain"):
                raise ValueError("unsupported content_type")
            if probe:
                entry["status"], reason = _probe(url, expected, mime)
                if reason: entry["reason"] = reason
            else:
                entry["status"] = "CONFIG_VALIDATED_NOT_PROBED"
        except (ValueError, TypeError) as exc:
            entry["reason"] = str(exc)
    if any(x["status"] == "FAIL" for x in report["probes"]):
        report["status"] = "FAIL"
    elif probe and all(x["status"] == "HTTP_PASS_BROWSER_UNVERIFIED" for x in report["probes"]):
        report["status"] = "HTTP_PASS_BROWSER_UNVERIFIED"
    elif probe:
        report["status"] = "INCOMPLETE_OR_UNVERIFIED"
    else:
        report["status"] = "CONFIG_VALIDATED_NOT_PROBED"
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--probe", action="store_true", help="Perform explicit loopback-only HTTP GETs")
    parser.add_argument("--report", type=Path, help="Write local JSON report")
    args = parser.parse_args(argv)
    try:
        if args.manifest.stat().st_size > 32768:
            raise ValueError("manifest too large")
        data = json.loads(args.manifest.read_text(encoding="utf-8"))
        report = inspect_manifest(data, probe=args.probe)
    except (OSError, ValueError, UnicodeError) as exc:
        report = {"schema": REPORT, "status": "FAIL", "issues": [str(exc)[:200]],
                  "hosted_browser_acceptance": "UNVERIFIED", "legacy_retirement_authorized": False}
    out = json.dumps(report, indent=2, sort_keys=True)
    print(out)
    if args.report:
        args.report.write_text(out + "\n", encoding="utf-8")
    return 0 if report["status"] in ("CONFIG_VALIDATED_NOT_PROBED", "HTTP_PASS_BROWSER_UNVERIFIED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
