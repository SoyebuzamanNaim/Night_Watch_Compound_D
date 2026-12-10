#!/usr/bin/env python3
"""Replay a supplied Night Watch fixture over real HTTP.

This is a client and contract comparator, not a Night Watch implementation.
Install the tested HTTP client with pip install -r tools/requirements.txt. It never starts a grader service,
changes a deployment, or embeds fixture answers in the target application.
"""

from __future__ import annotations

import argparse
import asyncio
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time
from typing import Any
from urllib.parse import urlsplit
import uuid

import httpx


MONEY_TYPES = {
    "TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY",
    "SALARY_CREDIT", "REMITTANCE_IN",
}
CORE_FIELDS = ("decision", "reason_codes", "matched_rules", "actions")


@dataclass
class WireResult:
    status: int | None
    body: Any
    elapsed_ms: float
    error: str | None = None


def strict_loads(text: str) -> Any:
    def reject_constant(value: str) -> None:
        raise ValueError("Non-JSON numeric constant: " + value)
    def finite_float(value: str) -> float:
        parsed = float(value)
        if not math.isfinite(parsed):
            raise ValueError("Non-finite JSON number")
        return parsed
    return json.loads(text, parse_constant=reject_constant, parse_float=finite_float)


def strict_equal(left: Any, right: Any) -> bool:
    """Type-preserving equality, including bool != integer."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            strict_equal(left[key], right[key]) for key in left
        )
    if isinstance(left, list):
        return len(left) == len(right) and all(
            strict_equal(a, b) for a, b in zip(left, right)
        )
    return left == right


async def request_json_async(
    client: httpx.AsyncClient,
    method: str, url: str, payload: Any = None, timeout: float = 8.0
) -> WireResult:
    started = time.perf_counter()
    headers = {"Accept": "application/json", "User-Agent": "NightWatchFixtureClient/1"}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
    status = None
    error = None
    body = None
    try:
        # One wall-time deadline covers connect, headers and the entire body.
        # A per-socket inactivity timeout alone does not stop a slow-drip body.
        async with asyncio.timeout(timeout):
            response = await client.request(method, url, content=data, headers=headers, timeout=timeout)
            status = response.status_code
            try:
                body = strict_loads(response.content.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                error = "Response body is not valid finite-number UTF-8 JSON"
    except TimeoutError:
        error = "Total response deadline exceeded"
    except Exception as exc:
        error = "Transport failure: " + type(exc).__name__
    return WireResult(status, body, (time.perf_counter() - started) * 1000, error)


def request_json(method: str, url: str, payload: Any = None, timeout: float = 8.0) -> WireResult:
    """Convenience single-request wrapper; fixture runs reuse one async client."""
    async def run() -> WireResult:
        async with httpx.AsyncClient(follow_redirects=False, trust_env=False) as client:
            return await request_json_async(client, method, url, payload, timeout)
    return asyncio.run(run())


def compare_delivery(
    delivery: dict[str, Any],
    actual: WireResult,
    known_facts: set[str] | None = None,
) -> list[str]:
    errors: list[str] = []
    expected_status = delivery["status"]
    expected = delivery["body"]
    if actual.error:
        errors.append(actual.error)
    if actual.status != expected_status:
        errors.append(f"HTTP status: expected {expected_status}, got {actual.status}")
    if actual.elapsed_ms >= 8000:
        errors.append(f"External 8-second limit exceeded: {actual.elapsed_ms:.3f} ms")
    if not isinstance(actual.body, dict):
        errors.append("Response must be a JSON object")
        return errors
    body = actual.body
    if expected_status != 200:
        if "error" not in body or not strict_equal(body["error"], expected.get("error")):
            errors.append("error code differs")
        return errors
    for field in CORE_FIELDS:
        if field not in body:
            errors.append(f"Missing required field: {field}")
        elif not strict_equal(body[field], expected[field]):
            errors.append(f"{field} differs (including JSON types or array order)")
    is_money = delivery["event"]["type"] in MONEY_TYPES
    if is_money:
        if type(body.get("balance_after")) is not int:
            errors.append("balance_after must be an integer on money events")
        elif not strict_equal(body["balance_after"], expected.get("balance_after")):
            errors.append("balance_after differs")
        if not isinstance(body.get("explanation"), str) or not body["explanation"].strip():
            errors.append("Money event requires a nonempty explanation")
    elif body.get("balance_after") is not None:
        errors.append("Non-money balance_after must be absent or null")

    expected_facts = expected.get("facts", {})
    if expected_facts and not isinstance(body.get("facts"), dict):
        errors.append("Missing or non-object required facts")
    elif "facts" in body and not isinstance(body["facts"], dict):
        errors.append("facts must be an object when present")
    else:
        facts = body.get("facts", {})
        for key, value in expected_facts.items():
            if key not in facts:
                errors.append(f"Missing fact: {key}")
            elif not strict_equal(facts[key], value):
                errors.append(f"Fact differs: {key}")
        for key in facts:
            if key.startswith("event."):
                errors.append(f"event.* must not be echoed in facts: {key}")
            elif known_facts and key in known_facts and key not in expected_facts:
                errors.append(f"Unused defined fact included: {key}")
        # Undefined names may be omitted or echoed null, per the specification.
    return errors


def build_schedule(fixture: dict[str, Any]) -> list[list[tuple[int, dict[str, Any]]]]:
    """Return sequential groups, with each OOO group's true dispatch order."""
    deliveries = fixture.get("deliveries")
    if not isinstance(deliveries, list) or not deliveries:
        raise ValueError("Fixture must contain a nonempty deliveries array")
    waves = fixture.get("waves", [])
    schedule: list[list[tuple[int, dict[str, Any]]]] = []
    consumed_blocks: set[int] = set()
    i = 0
    while i < len(deliveries):
        delivery = deliveries[i]
        if not isinstance(delivery, dict) or not isinstance(delivery.get("event"), dict):
            raise ValueError("Each delivery needs an event object")
        if type(delivery.get("status")) is not int or not isinstance(delivery.get("body"), dict):
            raise ValueError("Each delivery needs expected status and body")
        event = delivery["event"]
        if type(event.get("seq")) is not int or not isinstance(event.get("session_id"), str):
            raise ValueError("Event requires integer seq and string session_id")
        kind = delivery.get("wave", "seq")
        if kind == "seq":
            schedule.append([(i, delivery)])
            i += 1
            continue
        if kind != "ooo":
            raise ValueError("Unsupported fixture wave type: " + str(kind))
        block = delivery.get("block")
        if type(block) is not int or block < 0 or block >= len(waves):
            raise ValueError("OOO delivery has an invalid block index")
        if block in consumed_blocks:
            raise ValueError("OOO blocks must be contiguous in deliveries")
        consumed_blocks.add(block)
        wave = waves[block]
        if wave.get("kind") != "ooo" or not isinstance(wave.get("order"), list):
            raise ValueError("OOO block needs a kind and explicit order")
        group: list[tuple[int, dict[str, Any]]] = []
        while i < len(deliveries):
            item = deliveries[i]
            if item.get("wave") != "ooo" or item.get("block") != block:
                break
            group.append((i, item))
            i += 1
        by_seq: dict[int, tuple[int, dict[str, Any]]] = {}
        sessions: set[str] = set()
        for index, item in group:
            if type(item.get("status")) is not int or not isinstance(item.get("body"), dict):
                raise ValueError("OOO delivery lacks expected status/body")
            ev = item.get("event", {})
            seq = ev.get("seq")
            session = ev.get("session_id")
            if type(seq) is not int or not isinstance(session, str) or seq in by_seq:
                raise ValueError("Ambiguous or invalid seq in OOO block")
            sessions.add(session)
            by_seq[seq] = (index, item)
        order = wave["order"]
        if len(sessions) != 1 or any(type(seq) is not int for seq in order):
            raise ValueError("This fixture format requires one session per OOO block")
        if len(order) != len(by_seq) or set(order) != set(by_seq):
            raise ValueError("OOO order must name every delivery exactly once")
        schedule.append([by_seq[seq] for seq in order])
    unused = {idx for idx, wave in enumerate(waves) if wave.get("kind") == "ooo"} - consumed_blocks
    if unused:
        raise ValueError("Fixture has unused OOO waves")
    return schedule


def load_known_facts(pack_root: Path) -> set[str]:
    data = strict_loads((pack_root / "spec/FEATURE_REGISTRY.json").read_text(encoding="utf-8"))
    return {x["keyword"] for x in data["features"] + data["builtins"]}


def check_base_url(base_url: str) -> str:
    parsed = urlsplit(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Use an http(s) base URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Base URL must not contain credentials, query parameters or fragment")
    return base_url.rstrip("/")


async def _run_fixture(
    fixture: dict[str, Any],
    base_url: str,
    *,
    _client: httpx.AsyncClient,
    session_prefix: str | None = None,
    preserve_session_ids: bool = False,
    timeout: float = 8.0,
    stagger_ms: int = 20,
    readiness_seconds: float = 90.0,
    known_facts: set[str] | None = None,
    commit: str | None = None,
) -> dict[str, Any]:
    base_url = check_base_url(base_url)
    if type(stagger_ms) is not int or not 0 <= stagger_ms <= 100:
        raise ValueError("OOO stagger must be between 0 and 100 ms")
    if not math.isfinite(timeout) or not 0 < timeout <= 8.0:
        raise ValueError("Decision timeout must be positive and at most 8 seconds")
    if not math.isfinite(readiness_seconds) or readiness_seconds <= 0:
        raise ValueError("Readiness time must be positive and finite")
    if preserve_session_ids and session_prefix:
        raise ValueError("Choose either preserved session IDs or a prefix")
    work = deepcopy(fixture)
    prefix = session_prefix or "audit-" + uuid.uuid4().hex[:12]
    if not preserve_session_ids:
        for delivery in work["deliveries"]:
            delivery["event"]["session_id"] = prefix + ":" + delivery["event"]["session_id"]
    schedule = build_schedule(work)
    report: dict[str, Any] = {
        "tool": "NightWatchFixtureClient/1",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "base_url": base_url,
        "candidate_commit": commit,
        "reference_night": fixture.get("night"),
        "session_ids_preserved": preserve_session_ids,
        "session_prefix": None if preserve_session_ids else prefix,
        "scope": "Supplied fixture automated HTTP/graded-field checks only",
        "explanation_faithfulness": "MANUAL_REVIEW_REQUIRED",
        "hidden_tests": "NOT_AVAILABLE_NOT_RUN",
        "health": {},
        "dispatch_order": [],
        "dispatch_order_scope": "Client submission order; remote arrival/buffering needs server evidence",
        "deliveries": [],
    }
    readiness_start = time.monotonic()
    readiness_deadline = readiness_start + readiness_seconds
    attempts = 0
    while True:
        remaining = readiness_deadline - time.monotonic()
        if remaining <= 0:
            report["passed"] = False
            report["summary"] = {"deliveries": 0, "passed": 0, "failed": 0, "error": "Health readiness failed"}
            return report
        attempts += 1
        health = await request_json_async(_client, "GET", base_url + "/health", timeout=min(10.0, remaining))
        within_deadline = time.monotonic() <= readiness_deadline
        healthy = (
            within_deadline and health.status == 200
            and strict_equal(health.body, {"status": "ok"}) and not health.error
        )
        report["health"] = {
            "passed": healthy, "attempts": attempts, "status": health.status,
            "body": health.body, "elapsed_ms": round(health.elapsed_ms, 3), "error": health.error,
            "total_readiness_ms": round((time.monotonic() - readiness_start) * 1000, 3),
        }
        if healthy:
            break
        remaining = readiness_deadline - time.monotonic()
        if remaining <= 0:
            report["passed"] = False
            report["summary"] = {"deliveries": 0, "passed": 0, "failed": 0, "error": "Health readiness failed"}
            return report
        await asyncio.sleep(min(1.0, remaining))

    observed: dict[int, dict[str, Any]] = {}

    async def send(index: int, delivery: dict[str, Any]):
        result = await request_json_async(_client, "POST", base_url + "/decide", delivery["event"], timeout)
        return index, delivery, result

    for group in schedule:
        tasks = []
        for position, (index, delivery) in enumerate(group):
            if position:
                await asyncio.sleep(stagger_ms / 1000)
            event = delivery["event"]
            report["dispatch_order"].append(event["seq"])
            tasks.append(asyncio.create_task(send(index, delivery)))
        for task in asyncio.as_completed(tasks):
            index, delivery, result = await task
            errors = compare_delivery(delivery, result, known_facts)
            observed[index] = {
                "delivery_index": index,
                "session_id": delivery["event"]["session_id"],
                "seq": delivery["event"]["seq"],
                "type": delivery["event"]["type"],
                "expected_status": delivery["status"],
                "observed_status": result.status,
                "observed_body": result.body,
                "elapsed_ms": round(result.elapsed_ms, 3),
                "passed": not errors,
                "differences": errors,
            }
    records = [observed[index] for index in sorted(observed)]
    report["deliveries"] = records
    failures = sum(not record["passed"] for record in records)
    latencies = sorted(record["elapsed_ms"] for record in records)
    report["passed"] = failures == 0
    report["summary"] = {
        "deliveries": len(records), "passed": len(records) - failures, "failed": failures,
        "max_elapsed_ms": max(latencies, default=0),
        "p50_elapsed_ms": latencies[len(latencies) // 2] if latencies else None,
        "note": "Latency covers this fixture, not the full required burst/concurrent-session workload.",
    }
    return report


def run_fixture(fixture: dict[str, Any], base_url: str, **kwargs: Any) -> dict[str, Any]:
    async def run() -> dict[str, Any]:
        async with httpx.AsyncClient(
            follow_redirects=False, trust_env=False,
            limits=httpx.Limits(max_connections=32, max_keepalive_connections=32),
        ) as client:
            return await _run_fixture(fixture, base_url, _client=client, **kwargs)
    return asyncio.run(run())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--commit", help="Observed deployed SHA; do not guess")
    parser.add_argument("--session-prefix")
    parser.add_argument("--preserve-session-ids", action="store_true",
                        help="Use only when intentionally testing replay in an existing isolated session")
    parser.add_argument("--stagger-ms", type=int, default=20)
    parser.add_argument("--timeout", type=float, default=8.0)
    parser.add_argument("--readiness-seconds", type=float, default=90.0)
    args = parser.parse_args()
    try:
        fixture = strict_loads(args.fixture.read_text(encoding="utf-8"))
        report = run_fixture(
            fixture, args.base_url, session_prefix=args.session_prefix,
            preserve_session_ids=args.preserve_session_ids,
            timeout=args.timeout, stagger_ms=args.stagger_ms,
            readiness_seconds=args.readiness_seconds,
            known_facts=load_known_facts(Path(__file__).resolve().parents[1]),
            commit=args.commit,
        )
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"passed": report["passed"], **report["summary"], "report": str(args.report)}, ensure_ascii=False))
    print("Explanation meaning requires human review; this is not a hidden-test or uptime guarantee.")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
