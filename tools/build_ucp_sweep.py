"""Build the offline hardware verification plan from the UCP coverage ledger."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "docs/evidence/ucp306-parity-v1.json"
OUTPUT = ROOT / "docs/ucp-hardware-sweep-v1.json"
SUMMARY = ROOT / "docs/ucp-hardware-sweep.md"

STEPS = [
    "On an authorized off-air unit, record prefix, revision, firmware, UCP version and wheel hash.",
    "Confirm the stock label, model visibility and menu. Record the exact baseline and adjacent fields.",
    "Only for a reversible candidate with a known baseline, change one value in stock UCP and obtain independent readback or visual proof. The new generic web/Companion controls are fixture-only.",
    "Restore the exact baseline and verify affected and adjacent fields. Stop if restoration fails.",
    "Record pass, fail, inconclusive or not-tested locally. Skip destructive, persistent, unknown and unavailable controls.",
]


def disposition(prefix, site):
    field = site.get("field") or {}
    name = site.get("control") or ""
    if field.get("read_only"):
        return "read-only"
    if field.get("disabled") or site.get("offline_edit_disabled") or not name or not field:
        return "disabled"
    if name == "tally-target" and prefix == "OBA":
        return "disabled"
    if field.get("scope") in ("offline staged layout", "local staged layout", "offline layout catalog", "offline catalog selection") or name.startswith("layout-"):
        return "local-only"
    if name.startswith(("meter-pairs-", "graticule-all-")) or name == "umd-all":
        return "conditional-candidate"
    if name == "graticule-preset" or name.endswith("-graticule-preset"):
        return "conditional-candidate"
    return "candidate"


def build(ledger):
    models = {}
    for prefix, model in ledger["models"].items():
        controls = {}
        for site in model["sites"]:
            field = site.get("field") or {}
            name = site.get("control")
            names = list(dict.fromkeys(i["name"] for i in field.get("instances", [])
                                       if isinstance(i, dict) and i.get("name")))
            if not names:
                names = [name or "site-" + site["site"]]
            for instance in names:
                row = controls.setdefault(instance, {
                    "control": instance, "label": site.get("label"),
                    "disposition": disposition(prefix, site), "source_sites": [],
                    "action_values": [], "label_confidence": site["confidence"]["label"],
                    "hardware_confidence": site["confidence"]["hardware"],
                    "firmware_gate": site["gate"].get("firmware", "unverified"),
                })
                if site["site"] not in row["source_sites"]:
                    row["source_sites"].append(site["site"])
                values = [site.get("action_value")]
                values.extend(i.get("value") for i in field.get("instances", [])
                              if isinstance(i, dict) and i.get("name") == instance)
                for value in values:
                    if value is not None and value not in row["action_values"]:
                        row["action_values"].append(value)
        counts = {}
        for row in controls.values():
            key = row["disposition"]
            counts[key] = counts.get(key, 0) + 1
        models[prefix] = {"model": model["model"], "site_denominators": model["counts"],
                          "plan_counts": counts, "controls": list(controls.values())}
    return {"schema_version": 1, "executable_sha256": ledger["executable_sha256"],
            "scope": "Static candidates. Counts include inferred instances and unresolved sites. No automatic device operations.",
            "steps": STEPS, "restrictions": ["No flash programming", "No whole-bank restore",
                "No live operations without separate authorization",
                "Skip mixed or custom baselines for bulk and preset selectors",
                "Local-only controls require a local layout fixture"],
            "models": models}


def render(plan):
    lines = [
        "# UCP hardware verification sweep", "",
        "The [machine-readable plan](ucp-hardware-sweep-v1.json) lists source sites and",
        "dispositions for each prefix. Counts are inferred control instances, not confirmed",
        "visible controls. Candidate status requires model and firmware confirmation.", "",
        "## One sweep per device", "",
        *[f"{i}. {step}" for i, step in enumerate(plan["steps"], 1)], "",
        "Bulk meter and preset changes require a known, exactly restorable baseline.",
        "Skip mixed or custom baselines for those actions. Local-only layout controls",
        "require a supplied local layout fixture. Do not program flash or restore a whole bank.",
        "Live operations require separate authorization.", "",
        "## Model checklist", "",
        "| Prefix | Model | Candidates | Conditional | Local only | Read-only | Disabled |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for prefix, model in plan["models"].items():
        counts = model["plan_counts"]
        values = [counts.get(key, 0) for key in
                  ("candidate", "conditional-candidate", "local-only", "read-only", "disabled")]
        lines.append(f"| {prefix} | {model['model']} | " + " | ".join(map(str, values)) + " |")
    lines.extend(["", "Use the per-control entries in the JSON and the bundled SWEEP.md",
                  "to record the actual label, baseline, requested value, independent evidence",
                  "and exact restoration. Report inconclusive when visibility or behavior differs.", ""])
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    plan = build(json.loads(LEDGER.read_text()))
    result = json.dumps(plan, indent=2) + "\n"
    summary = render(plan)
    if args.check:
        if OUTPUT.read_text() != result or SUMMARY.read_text() != summary:
            raise SystemExit("hardware sweep plan is stale")
    else:
        OUTPUT.write_text(result)
        SUMMARY.write_text(summary)
