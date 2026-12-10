"""Tests of the supplied client/comparator, NOT the contest application.

The local HTTP stub below deliberately returns fixture bodies only to prove
client dispatch and comparison mechanics. It must never be deployed as an
application or represented as a real Night Watch engine.
"""

from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import time
import unittest

from replay_night import (
    WireResult, build_schedule, check_base_url, compare_delivery,
    load_known_facts, run_fixture, strict_equal, strict_loads,
    request_json,
)


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = strict_loads((ROOT / "sources/Night_Watch_Night_0.json").read_text())
FACTS = load_known_facts(ROOT)
MONEY = FIXTURE["deliveries"][5]


def wire(body=None, status=200, elapsed_ms=1.0):
    return WireResult(status, deepcopy(MONEY["body"] if body is None else body), elapsed_ms)


class ComparatorTests(unittest.TestCase):
    def test_original_response_passes(self):
        self.assertEqual(compare_delivery(MONEY, wire(), FACTS), [])

    def test_explanation_words_need_not_equal_reference(self):
        result = wire()
        result.body["explanation"] = "A hold was applied because the takeover rule matched."
        self.assertEqual(compare_delivery(MONEY, result, FACTS), [])

    def test_empty_explanation_fails(self):
        result = wire()
        result.body["explanation"] = " "
        self.assertTrue(compare_delivery(MONEY, result, FACTS))

    def test_bool_cannot_replace_integer(self):
        result = wire()
        result.body["balance_after"] = True
        self.assertTrue(compare_delivery(MONEY, result, FACTS))

    def test_wrong_core_fields_are_detected(self):
        for key, wrong in [
            ("decision", "APPROVE"), ("reason_codes", ["NONE"]),
            ("matched_rules", []), ("actions", [{"type": "FREEZE", "account_id": "A-113"}]),
        ]:
            with self.subTest(field=key):
                result = wire()
                result.body[key] = wrong
                self.assertTrue(compare_delivery(MONEY, result, FACTS))

    def test_missing_required_field_fails(self):
        result = wire()
        del result.body["actions"]
        self.assertTrue(compare_delivery(MONEY, result, FACTS))

    def test_wrong_fact_and_missing_fact_fail(self):
        for mode in ("wrong", "missing"):
            with self.subTest(mode=mode):
                result = wire()
                if mode == "wrong":
                    result.body["facts"]["f.failed_logins_45m"] = 3
                else:
                    del result.body["facts"]["f.failed_logins_45m"]
                self.assertTrue(compare_delivery(MONEY, result, FACTS))

    def test_type_mismatch_in_fact_fails(self):
        result = wire()
        result.body["facts"]["counterparty.is_new"] = 1
        self.assertTrue(compare_delivery(MONEY, result, FACTS))

    def test_optional_nonmoney_forms(self):
        delivery = FIXTURE["deliveries"][0]
        body = deepcopy(delivery["body"])
        body.update({"balance_after": None, "facts": {}})
        self.assertEqual(compare_delivery(delivery, wire(body), FACTS), [])

    def test_nonmoney_numeric_balance_fails(self):
        delivery = FIXTURE["deliveries"][0]
        body = deepcopy(delivery["body"])
        body["balance_after"] = 0
        self.assertTrue(compare_delivery(delivery, wire(body), FACTS))

    def test_unknown_extra_fact_and_top_level_field_are_ignored(self):
        result = wire()
        result.body["facts"]["f.undefined_risk"] = None
        result.body["debug_id"] = "irrelevant"
        self.assertEqual(compare_delivery(MONEY, result, FACTS), [])

    def test_unused_known_fact_fails(self):
        result = wire()
        result.body["facts"]["f.card_cnt_5m"] = 0
        self.assertTrue(compare_delivery(MONEY, result, FACTS))

    def test_event_fact_echo_fails(self):
        result = wire()
        result.body["facts"]["event.amount"] = 15000
        self.assertTrue(compare_delivery(MONEY, result, FACTS))

    def test_wrong_status_and_timeout_fail(self):
        self.assertTrue(compare_delivery(MONEY, wire(status=500), FACTS))
        self.assertTrue(compare_delivery(MONEY, wire(elapsed_ms=8000), FACTS))

    def test_error_response_exact_code(self):
        delivery = {"event": {"type": "TRANSFER"}, "status": 409, "body": {"error": "STALE_SEQ"}}
        self.assertEqual(compare_delivery(delivery, wire({"error": "STALE_SEQ"}, 409)), [])
        self.assertTrue(compare_delivery(delivery, wire({"error": "PAYLOAD_MISMATCH"}, 409)))

    def test_nonobject_and_nonjson_fail(self):
        self.assertTrue(compare_delivery(MONEY, WireResult(200, [], 1), FACTS))
        self.assertTrue(compare_delivery(MONEY, WireResult(200, None, 1, "not JSON"), FACTS))

    def test_array_order_matters(self):
        self.assertFalse(strict_equal(["A", "B"], ["B", "A"]))

    def test_json_key_order_does_not_matter(self):
        self.assertTrue(strict_equal({"a": 1, "b": True}, {"b": True, "a": 1}))

    def test_large_integer_and_bool_strictness(self):
        value = 9007199254740993
        self.assertEqual(strict_loads(str(value)), value)
        self.assertFalse(strict_equal(True, 1))
        self.assertFalse(strict_equal(value, float(value)))

    def test_nonjson_numeric_constants_rejected(self):
        for value in ("NaN", "Infinity", "-Infinity", "1e309"):
            with self.assertRaises(ValueError):
                strict_loads(value)


class ScheduleTests(unittest.TestCase):
    def test_actual_wave_order(self):
        groups = build_schedule(FIXTURE)
        self.assertEqual([d["event"]["seq"] for group in groups for _, d in group], [1, 2, 4, 3, 5, 6, 7])
        self.assertEqual([len(group) for group in groups], [1, 1, 2, 1, 1, 1])

    def test_bad_wave_order_rejected(self):
        broken = deepcopy(FIXTURE)
        broken["waves"][0]["order"] = [4, 4]
        with self.assertRaises(ValueError):
            build_schedule(broken)

    def test_unknown_wave_rejected(self):
        broken = deepcopy(FIXTURE)
        broken["deliveries"][1]["wave"] = "unsupported"
        with self.assertRaises(ValueError):
            build_schedule(broken)

    def test_url_credentials_rejected(self):
        for url in ("https://user:secret@example.test", "https://example.test?k=secret", "file:///tmp/a"):
            with self.assertRaises(ValueError):
                check_base_url(url)

    def test_caller_fixture_not_mutated(self):
        before = deepcopy(FIXTURE)
        build_schedule(FIXTURE)
        self.assertEqual(FIXTURE, before)

    def test_invalid_timing_parameters_rejected(self):
        for params in (
            {"readiness_seconds": float("nan")},
            {"readiness_seconds": 0},
            {"readiness_seconds": float("inf")},
            {"timeout": float("nan")},
            {"stagger_ms": 101},
        ):
            with self.subTest(params=params), self.assertRaises(ValueError):
                run_fixture(FIXTURE, "http://127.0.0.1:1", **params)


class HttpTransportTests(unittest.TestCase):
    def test_real_http_dispatches_4_without_waiting_before_3(self):
        by_seq = {item["event"]["seq"]: item for item in FIXTURE["deliveries"]}
        arrivals = []
        session_ids = []
        seen_three = threading.Event()
        lock = threading.Lock()

        class FixtureTransportStub(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, body, status=200):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self.reply({"status": "ok"} if self.path == "/health" else {}, 200)

            def do_POST(self):
                event = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seq = event["seq"]
                with lock:
                    arrivals.append(seq)
                    session_ids.append(event["session_id"])
                if seq == 3:
                    seen_three.set()
                if seq == 4 and not seen_three.wait(1.0):
                    self.reply({"error": "CLIENT_WAITED_FOR_4_BEFORE_SENDING_3"}, 500)
                    return
                item = by_seq[seq]
                self.reply(item["body"], item["status"])

        server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureTransportStub)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        before = deepcopy(FIXTURE)
        try:
            report = run_fixture(
                FIXTURE, f"http://127.0.0.1:{server.server_port}",
                readiness_seconds=1, known_facts=FACTS, session_prefix="tool-selftest",
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
        self.assertTrue(report["passed"], report)
        self.assertEqual(arrivals, [1, 2, 4, 3, 5, 6, 7])
        self.assertEqual(report["summary"]["deliveries"], 7)
        self.assertEqual(set(session_ids), {"tool-selftest:S-014"})
        self.assertEqual(FIXTURE, before)
        self.assertEqual(report["hidden_tests"], "NOT_AVAILABLE_NOT_RUN")


class ErrorAndDeadlineTransportTests(unittest.TestCase):
    """Real loopback wire tests for the client, not for a competition engine."""

    @classmethod
    def setUpClass(cls):
        class WireStub(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                try:
                    if self.path in ("/409", "/422"):
                        status = int(self.path[1:])
                        code = "STALE_SEQ" if status == 409 else "COMPILATION_FAILED"
                        data = json.dumps({"error": code}).encode()
                        self.send_response(status)
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                    elif self.path == "/slow":
                        self.send_response(200)
                        self.send_header("Content-Length", "100")
                        self.end_headers()
                        for _ in range(100):
                            self.wfile.write(b" ")
                            self.wfile.flush()
                            time.sleep(0.02)
                    elif self.path == "/health":
                        time.sleep(0.15)
                        data = b'{"status":"ok"}'
                        self.send_response(200)
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), WireStub)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_http_409_and_422_bodies_are_preserved(self):
        for status, code in ((409, "STALE_SEQ"), (422, "COMPILATION_FAILED")):
            with self.subTest(status=status):
                result = request_json("GET", self.base + "/" + str(status), timeout=1)
                self.assertEqual(result.status, status)
                self.assertEqual(result.body, {"error": code})
                self.assertIsNone(result.error)

    def test_slow_drip_respects_total_deadline(self):
        result = request_json("GET", self.base + "/slow", timeout=0.07)
        self.assertIn("deadline", result.error.lower())
        self.assertLess(result.elapsed_ms, 500)

    def test_late_health_does_not_pass(self):
        report = run_fixture(
            FIXTURE, self.base, readiness_seconds=0.04, known_facts=FACTS
        )
        self.assertFalse(report["passed"])
        self.assertFalse(report["health"]["passed"])
        self.assertEqual(report["deliveries"], [])
        self.assertEqual(report["summary"]["error"], "Health readiness failed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
