"""Local, manually reviewed hardware beta reports."""

import json
from pathlib import Path

from .variants import dispatch

SCHEMA = "decimator-net-hardware-beta/1"
RESULTS = ("pass", "fail", "inconclusive", "not-tested")


def template():
    return {
        "schema": SCHEMA,
        "candidate_version": "0.2.0b78",
        "wheel_sha256": "",
        "model_prefix": "",
        "hardware_revision": "",
        "firmware": "",
        "ucp_version": "",
        "results": [{
            "control": "",
            "menu_option": "",
            "baseline": "",
            "requested": "",
            "expected": "",
            "observed": "",
            "independent_evidence": "",
            "restore": "not-tested",
            "result": "not-tested",
            "reproduction": "",
        }],
    }


def validate(report):
    """Validate a completed report without reading attachments or contacting devices."""
    shape = template()
    if not isinstance(report, dict) or set(report) != set(shape):
        raise ValueError("report must contain exactly the template fields")
    if report["schema"] != SCHEMA:
        raise ValueError("unsupported report schema")
    for key in set(shape) - {"results"}:
        if not isinstance(report[key], str) or not report[key].strip():
            raise ValueError(f"{key} must be filled in")
    digest = report["wheel_sha256"]
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("wheel_sha256 must be a lowercase SHA-256 digest")
    if report["model_prefix"] not in dispatch():
        raise ValueError("model_prefix must be a supported three-letter prefix")
    if not isinstance(report["results"], list) or not report["results"]:
        raise ValueError("results must contain at least one control")
    for row in report["results"]:
        if not isinstance(row, dict) or set(row) != set(shape["results"][0]):
            raise ValueError("result must contain exactly the template fields")
        if any(not isinstance(value, str) for value in row.values()):
            raise ValueError("result fields must be strings")
        if not row["control"].strip() or row["result"] not in RESULTS:
            raise ValueError("each result needs a control and valid result")
        if row["restore"] not in ("exact", "failed", "not-tested"):
            raise ValueError("restore must be exact, failed or not-tested")
        if row["result"] in ("pass", "fail") and not all(
            row[key].strip() for key in ("baseline", "requested", "expected", "observed")
        ):
            raise ValueError("pass/fail results need baseline, requested, expected and observed")
        if row["result"] == "pass" and (row["restore"] != "exact" or not row["independent_evidence"].strip()):
            raise ValueError("pass requires independent evidence and exact restoration")
    return report


def write_template(path):
    with Path(path).open("x", encoding="utf-8") as output:
        json.dump(template(), output, indent=2)
        output.write("\n")


def read_report(path):
    return validate(json.loads(Path(path).read_text(encoding="utf-8")))
