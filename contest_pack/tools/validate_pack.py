#!/usr/bin/env python3
"""Validate this prompt/reference/client pack, not an implemented application."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import unicodedata


OPERATORS = {"eq", "neq", "gt", "gte", "lt", "lte", "in", "not_in", "contains_any", "is_missing"}
EXPECTED_FEATURES = set("""
f.agents_90m f.bills_20m f.card_30m f.card_cnt_5m f.card_count_10m
f.card_max_120m f.card_max_30m f.card_txn_15m f.cash_count_60m
f.cash_max_45m f.cashouts_10m f.cp_senders_30m f.cust_amt_60m
f.dev_big_60m f.dev_fail_30m f.dev_people_60m f.devices_60m f.failed_25m
f.failed_logins_20m f.failed_logins_30m f.failed_logins_45m f.failed_logins_60m
f.last_memo f.last_out_memo f.last_reset_method f.mins_since_device_change
f.mins_since_fail f.mins_since_login f.mins_since_out f.mins_since_reset
f.mins_since_sim_swap f.new_device f.out_cnt_60m
f.out_count_10m f.out_count_15m f.out_count_20m f.out_count_25m f.out_count_30m
f.out_new_sum_90m f.out_sum_30m_inc f.out_sum_15m f.out_sum_30m
f.out_sum_60m f.out_sum_90m f.payers_60m f.senders_15m f.senders_to_cp_60m
f.small_card_10m f.tr_max_60m
""".split())
EXPECTED_BUILTINS = {
    "account.balance", "txn.hour", "txn.geo_is_home",
    "txn.amount_pct_of_monthly_avg", "counterparty.is_new",
    "counterparty.first_seen_days", "counterparty.confirmed_fraud",
    "counterparty.mins_since_beneficiary_add",
}
CURRENT_INCLUSIVE = {
    "f.agents_90m", "f.card_max_120m", "f.cp_senders_30m",
    "f.out_sum_30m_inc", "f.senders_15m", "f.senders_to_cp_60m",
}


def reference_leaf(present, fact, op, value):
    """Small independent check of curated vectors, not app production code."""
    if op == "is_missing":
        return not present or fact is None
    if not present or fact is None:
        return False
    if op in {"eq", "neq"}:
        if type(fact) is not type(value):
            return False
        return (fact == value) if op == "eq" else (fact != value)
    if op in {"gt", "gte", "lt", "lte"}:
        if type(fact) is not int or type(value) is not int:
            return False
        return {"gt": fact > value, "gte": fact >= value, "lt": fact < value, "lte": fact <= value}[op]
    if op in {"in", "not_in"}:
        if not isinstance(value, list):
            return False
        found = any(type(item) is type(fact) and item == fact for item in value)
        return found if op == "in" else not found
    if op == "contains_any":
        if not isinstance(fact, str) or not isinstance(value, list) or any(not isinstance(x, str) for x in value):
            return False
        normal = lambda x: unicodedata.normalize("NFC", x).lower()
        return any(normal(needle) in normal(fact) for needle in value)
    raise ValueError("Undefined operator in curated vectors")


def reference_condition(condition, facts):
    if "all" in condition:
        return all(reference_condition(c, facts) for c in condition["all"])
    if "any" in condition:
        return any(reference_condition(c, facts) for c in condition["any"])
    if "not" in condition:
        return not reference_condition(condition["not"], facts)
    key = condition["fact"]
    return reference_leaf(key in facts, facts.get(key), condition["op"], condition.get("value"))


def validate(root: Path, report_path: Path) -> dict:
    checks = []

    def check(name, condition, details=None):
        checks.append({"check": name, "status": "PASS" if condition else "FAIL", "details": details})

    required = [
        "START_HERE_BN.md", "RUN_ALL_PROMPTS.md", "AGENTS.md", "DECISIONS.md",
        "SKILLS_AND_TOOLS.md", "spec/API_CONTRACT.md", "spec/ARCHITECTURE.md",
        "spec/ASSUMPTIONS.md", "spec/SEMANTICS.md", "spec/CONFORMANCE_MATRIX.md",
        "spec/FEATURE_REGISTRY.json", "spec/COMPILER_PROVIDER_CONTRACT.md",
        "spec/AI_PROVIDER_SOURCES.md", "spec/INFRA_SOURCES.md",
        "tests/OPERATOR_VECTORS.json", "tests/SCENARIO_MATRIX.md",
        "tests/COMPILER_SCENARIOS.md", "deployment/RENDER_SUPABASE_UPTIME.md",
        "deployment/REDIS_DECISION.md", "deployment/.env.example",
        "tools/replay_night.py", "tools/test_replay_tool.py",
        "tools/validate_pack.py", "tools/requirements.txt", "tools/README.md",
        "sources/SOURCE_MANIFEST.json", "evidence/APPLICATION_STATUS.json",
    ]
    missing = [name for name in required if not (root / name).is_file() or (root / name).stat().st_size == 0]
    check("Required deliverables present and nonempty", not missing, missing)
    prompts = sorted((root / "prompts").glob("*.md"))
    prefixes = [p.name.split("_", 1)[0] for p in prompts]
    check("13 ordered prompts 00 through 12", prefixes == [f"{i:02d}" for i in range(13)], prefixes)
    json_errors = []
    for path in root.rglob("*.json"):
        if path == report_path:
            continue
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            json_errors.append({"path": str(path.relative_to(root)), "error": type(exc).__name__})
    check("JSON artifacts parse", not json_errors, json_errors)
    source_manifest = json.loads((root / "sources/SOURCE_MANIFEST.json").read_text())
    source_results = []
    for record in source_manifest:
        path = root / record["path"]
        data = path.read_bytes()
        source_results.append({
            "path": record["path"],
            "passed": len(data) == record["size_bytes"] and hashlib.sha256(data).hexdigest() == record["sha256"],
        })
    check("Four original source copies retain recorded bytes", len(source_results) == 4 and all(x["passed"] for x in source_results), source_results)
    registry = json.loads((root / "spec/FEATURE_REGISTRY.json").read_text())
    feature_names = [x["keyword"] for x in registry["features"]]
    builtin_names = [x["keyword"] for x in registry["builtins"]]
    check("All 49 expanded feature names, no duplicates", len(feature_names) == 49 and set(feature_names) == EXPECTED_FEATURES, len(feature_names))
    check("All 8 built-ins, no duplicates", len(builtin_names) == 8 and set(builtin_names) == EXPECTED_BUILTINS, len(builtin_names))
    check("36 explicit event paths", len(set(registry["explicit_event_fields"])) == len(registry["explicit_event_fields"]) == 36)
    included = {x["keyword"] for x in registry["features"] if x["include_current_event"]}
    check("Exactly six current-inclusive features", included == CURRENT_INCLUSIVE, sorted(included))
    metadata_missing = []
    for feature in registry["features"]:
        for key in ("group_key", "history_event_types", "filters", "window_minutes", "empty_value", "temporal_latest", "source"):
            if key not in feature:
                metadata_missing.append(feature["keyword"] + ":" + key)
    check("Feature metadata complete", not metadata_missing, metadata_missing)
    vectors = json.loads((root / "tests/OPERATOR_VECTORS.json").read_text())
    leaf = vectors["leaf_vectors"]
    conditions = vectors["condition_vectors"]
    failures = []
    for vector in leaf:
        result = reference_leaf(vector["fact_present"], vector["fact"], vector["operator"], vector["value"])
        if type(vector["expected"]) is not bool or result is not vector["expected"]:
            failures.append(vector["id"])
    for vector in conditions:
        result = reference_condition(vector["condition"], vector["facts"])
        if type(vector["expected"]) is not bool or result is not vector["expected"]:
            failures.append(vector["id"])
    all_ids = [x["id"] for x in leaf + conditions]
    check("66 leaf and 8 condition vectors; unique IDs and all 10 operators",
          len(leaf) == 66 and len(conditions) == 8 and len(set(all_ids)) == 74
          and {x["operator"] for x in leaf} == OPERATORS,
          {"leaf": len(leaf), "condition": len(conditions)})
    check("74 curated expected values agree with independent small reference checks", not failures, failures)
    env = (root / "deployment/.env.example").read_text()
    env_pairs = [line.split("=", 1) for line in env.splitlines() if line and not line.startswith("#")]
    env_map = dict(env_pairs)
    check("Environment keys unique, provider secrets empty, Redis disabled",
          len(env_pairs) == len(env_map)
          and env_map.get("GEMINI_API_KEY") == ""
          and env_map.get("GROQ_API_KEY") == ""
          and env_map.get("ENABLE_REDIS") == "false")
    check("Shared request/compiler caps consistent in environment",
          all(env_map.get(k) == v for k, v in {
              "REQUEST_DEADLINE_MS": "7300", "COMPILER_TOTAL_BUDGET_MS": "5200",
              "GEMINI_TIMEOUT_MS": "2800", "GROQ_TIMEOUT_MS": "2000",
          }.items()))
    secret_hits = []
    pattern = re.compile(r"AIza[0-9A-Za-z_-]{30,}|gsk_[A-Za-z0-9]{20,}|sk-(?:proj-)?[A-Za-z0-9_-]{25,}")
    text_files = []
    text_integrity_issues = []
    for path in root.rglob("*"):
        if path.is_file() and path.suffix in {".md", ".json", ".py", ".txt", ".example"} and path != report_path:
            text_files.append(path)
            text = path.read_text(encoding="utf-8")
            # Original attachments must keep their exact bytes, including an
            # original missing final newline. Formatting rules apply to ours.
            original_source = path.parent == root / "sources" and path.name != "SOURCE_MANIFEST.json"
            if "\x00" in text or (not original_source and not text.endswith("\n")):
                text_integrity_issues.append(str(path.relative_to(root)))
            if pattern.search(text):
                secret_hits.append(str(path.relative_to(root)))
    check("UTF-8 text integrity without reformatting original attachments", not text_integrity_issues, text_integrity_issues)
    check("No recognizable real provider key patterns in text artifacts", not secret_hits, secret_hits)
    compile_failures = []
    for path in (root / "tools").glob("*.py"):
        try:
            compile(path.read_text(), str(path), "exec")
        except SyntaxError:
            compile_failures.append(path.name)
    check("Python helper syntax", not compile_failures, compile_failures)
    command = [sys.executable, "-m", "unittest", "discover", "-s", "tools", "-p", "test_replay_tool.py", "-v"]
    run = subprocess.run(command, cwd=root, text=True, capture_output=True, timeout=30)
    output = run.stdout + run.stderr
    match = re.search(r"Ran (\d+) tests", output)
    tests_run = int(match.group(1)) if match else 0
    check("Replay-tool unit and real-loopback transport tests", run.returncode == 0 and tests_run >= 30,
          {"command": command, "exit_code": run.returncode, "tests_run": tests_run})
    log_path = root / "evidence/replay-tool-tests.txt"
    log_path.write_text(output, encoding="utf-8")
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "Prompt pack, reference-vector validation and replay client only; NOT application or deployment testing",
        "python_version": sys.version.split()[0],
        "checks": checks,
        "passed": all(item["status"] == "PASS" for item in checks),
        "summary": {
            "pack_checks": len(checks), "failed_pack_checks": sum(x["status"] != "PASS" for x in checks),
            "prompt_files": len(prompts), "features": len(feature_names), "builtins": len(builtin_names),
            "leaf_vectors": len(leaf), "condition_vectors": len(conditions),
            "replay_tool_tests": tests_run,
        },
        "application_status": json.loads((root / "evidence/APPLICATION_STATUS.json").read_text()),
        "test_log": "evidence/replay-tool-tests.txt",
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    report_path = args.report.resolve() if args.report else root / "evidence/PACK_VALIDATION.json"
    result = validate(root, report_path)
    print(json.dumps({"passed": result["passed"], **result["summary"], "report": str(report_path)}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
