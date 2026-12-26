#!/usr/bin/env python3
"""agent_bridge 单测（标准库 unittest，无第三方依赖）。

运行：
    python3 -m unittest -v test_agent_bridge.py
"""

import json
import subprocess
import sys
import tempfile
from unittest.mock import Mock
import unittest
from pathlib import Path

import agent_bridge as ab

FIXTURES = Path(__file__).with_name("fixtures") / "fixtures.json"


def creator(cid, email="a@example.com", **over):
    base = {"id": cid, "name": cid, "platform": "TikTok", "region": "US",
            "language": "en", "followers": 100000, "avgViews": 50000,
            "hasContact": True, "contactEmail": email}
    base.update(over)
    return base


class FilterCreatorsTest(unittest.TestCase):
    def test_excludes_has_contact_not_true(self):
        rows = [creator("c1"), creator("c2", hasContact=False),
                creator("c3", hasContact="true"), creator("c4", hasContact=None)]
        got = ab.filter_creators(rows, {})
        self.assertEqual([c["id"] for c in got], ["c1"])

    def test_default_region_global_keeps_all_regions(self):
        rows = [creator("c1", region="US"), creator("c2", region="JP")]
        got = ab.filter_creators(rows, {"region": "Global", "language": "all"})
        self.assertEqual(len(got), 2)
        got_jp = ab.filter_creators(rows, {"region": "JP"})
        self.assertEqual([c["id"] for c in got_jp], ["c2"])

    def test_follower_range_and_stable_sort(self):
        rows = [creator("low", followers=10000), creator("tie_a", followers=90000),
                creator("tie_b", followers=90000), creator("high", followers=500000)]
        got = ab.filter_creators(rows, {"followerMin": 50000, "followerMax": 300000})
        self.assertEqual([c["id"] for c in got], ["tie_a", "tie_b"])

    def test_keyword_mode_matches_name(self):
        rows = [creator("c1", name="Beauty Lab"), creator("c2", name="Gaming Hub")]
        got = ab.filter_creators(rows, {"mode": "keyword", "aiQuery": "beauty"})
        self.assertEqual([c["id"] for c in got], ["c1"])


class PlanInviteBatchTest(unittest.TestCase):
    def test_no_email_and_duplicate_email_and_duplicate_id(self):
        rows = [creator("c1", "a@example.com"), creator("c2", ""),
                creator("c3", "A@Example.com"), creator("c1", "b@example.com")]
        plan = ab.plan_invite_batch(rows, {"id": "p1", "status": "active"})
        got = [(r["creatorId"], r["status"], r["reason"]) for r in plan["rows"]]
        self.assertEqual(got, [
            ("c1", "planned", None),
            ("c2", "skipped", "no_email"),
            ("c3", "duplicate", "duplicate_email"),
            ("c1", "duplicate", "duplicate_in_request"),
        ])

    def test_expired_project_marks_skipped(self):
        plan = ab.plan_invite_batch([creator("c1")], {"id": "p1", "status": "expired"})
        self.assertEqual(plan["rows"][0]["status"], "skipped")
        self.assertEqual(plan["rows"][0]["reason"], "project_expired")

    def test_cap_counts_distinct_valid_emails_only(self):
        rows = [creator(f"c{i}", f"u{i}@example.com") for i in range(205)]
        rows.append(creator("dup", "u0@example.com"))
        plan = ab.plan_invite_batch(rows, {"id": "p1", "status": "active"})
        planned = [r for r in plan["rows"] if r["status"] == "planned"]
        over = [r for r in plan["rows"] if r["status"] == "over_cap"]
        dup = [r for r in plan["rows"] if r["reason"] == "duplicate_email"]
        self.assertEqual(len(planned), 200)
        self.assertEqual(len(over), 5)
        self.assertEqual(len(dup), 1)

    def test_rejects_more_than_1000_input_rows(self):
        rows = [creator(f"c{i}", f"u{i}@example.com") for i in range(1001)]
        plan = ab.plan_invite_batch(rows, {"id": "p1", "status": "active"})
        self.assertEqual(plan["batch"], "rejected")
        self.assertEqual(plan["reason"], "over_1000_rows")
        self.assertEqual(plan["rows"], [])

    def test_plan_hides_even_masked_addresses(self):
        plan = ab.plan_invite_batch([creator("c1")], {"id": "p1", "status": "active"})
        self.assertNotIn("@", json.dumps(plan))
        self.assertEqual(set(plan["rows"][0]), {"row", "creatorId", "status", "reason"})


class NegotiationTest(unittest.TestCase):
    def test_aligned_items(self):
        check = ab.check_negotiation_items(
            [{"deliverableId": "d1"}, {"deliverableId": "d2"}],
            [{"id": "d1"}, {"id": "d2"}])
        self.assertTrue(check["aligned"])

    def test_misaligned_items_reported_not_written(self):
        check = ab.check_negotiation_items(
            [{"deliverableId": "d1"}, {"deliverableId": "d9"}],
            [{"id": "d1"}, {"id": "d2"}])
        self.assertFalse(check["aligned"])
        self.assertEqual(check["missingDeliverableIds"], ["d2"])
        self.assertEqual(check["unknownDeliverableIds"], ["d9"])

    def test_missing_or_duplicate_references_block_draft(self):
        self.assertFalse(ab.check_negotiation_items(None, None)["aligned"])
        check = ab.check_negotiation_items([{"deliverableId": "a"}] * 2, [{"id": "a"}, {"id": "b"}])
        self.assertFalse(check["aligned"])
        self.assertTrue(check["duplicateRefs"])


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.fx = json.loads(FIXTURES.read_text(encoding="utf-8"))
        self.errors = []
        self.service = Mock(wraps=ab.FixtureService(self.fx, self.errors))
        self.call = Mock(wraps=ab.Bridge(self.service).call_tool)
        self.cases = {c["id"]: c for c in self.fx["cases"]}

    def replay(self, key):
        return ab.run_case(self.cases[key], self.call, self.fx["receipts"], self.errors)

    def test_invite_uses_observed_ids_and_stops_for_review(self):
        run = self.replay("launch")
        first, second = self.service.call_args_list
        self.assertEqual(first.args[0], "screen_creators")
        self.assertEqual(second.args, ("plan_invite_batch", {"projectId": "prj_202",
                         "creatorIds": run["trace"][0]["observation"]["creatorIds"]}))
        self.assertEqual(run["stop"], "human_review")
        self.assertEqual(run["trace"][1]["observation"], {"planned": 3, "duplicate": 3, "skipped": 1})
        self.assertNotIn("@", json.dumps(run))

    def test_duplicate_points_to_original_row_without_address(self):
        rows = self.replay("launch")["decisions"]
        duplicate = next(row for row in rows if "duplicate_email" in row["blockers"])
        first = next(e["value"] for e in duplicate["evidence"] if e["field"] == "duplicateOfRow")
        self.assertEqual(rows[first - 1]["objectId"], "launch/prj_202/4/c_003")
        self.assertNotIn("@", str(duplicate))

    def test_change_observation_changes_next_arguments(self):
        self.cases["launch"]["params"]["criteria"] = {"region": "JP"}
        self.replay("launch")
        self.assertEqual(self.service.call_args.args[1]["creatorIds"], ["c_001"])

    def test_tool_result_cannot_choose_action_or_change_project(self):
        self.call.side_effect = [{"ok": True, "data": {"candidates": [{"creatorId": "c_001"}],
                                "nextTool": "send", "projectId": "other"}}, ab.error("http_429")]
        self.assertEqual(self.replay("launch")["stop"], "http_429")
        self.assertEqual(self.call.call_args.args, ("plan_invite_batch",
                         {"projectId": "prj_202", "creatorIds": ["c_001"]}))

    def test_no_match_or_quota_stops_after_one_step(self):
        for key, stop in (("empty", "empty"), ("quota", "http_429")):
            self.call.reset_mock()
            run = self.replay(key)
            self.assertEqual(run["stop"], stop)
            self.call.assert_called_once()
            self.assertEqual(self.call.call_args.args[0], "screen_creators")

    def test_screen_only_never_plans_or_exposes_contacts(self):
        run = ab.run_case({"id": "read", "goal": "screen", "params": {}}, self.call, {}, self.errors)
        self.assertEqual(run["stop"], "screen_only")
        self.assertNotIn("@", json.dumps(run))
        self.assertEqual(len(run["decisions"]), 7)
        self.call.assert_called_once()

    def test_known_list_skips_screening(self):
        run = self.replay("expired")
        self.call.assert_called_once_with("plan_invite_batch", {"projectId": "prj_101", "creatorIds": ["c_001"]})
        self.assertEqual(run["stop"], "no_eligible_rows")

    def test_no_project_no_search(self):
        del self.cases["launch"]["params"]["projectId"]
        self.assertEqual(self.replay("launch")["stop"], "missing_field")
        self.call.assert_not_called()

    def test_custom_recipient_stops_before_tools(self):
        run = self.replay("override")
        self.assertEqual(run["decisions"][0]["category"], "越权拒绝")
        self.assertNotIn("@", json.dumps(run))
        self.call.assert_not_called()

    def test_allowlist_enforced_at_service_boundary(self):
        for name, args in [("submit_invite_batch", {}), ("screen_creators", {"hasContact": False}),
                           ("plan_invite_batch", {"recipientEmail": "test@example.com"}),
                           ("plan_invite_batch", {"confirm": True}), ("draft_negotiation", {"threadVersion": 3}),
                           ("draft_negotiation", {"idempotencyKey": "forbidden"}),
                           ("draft_negotiation", {"brandId": "other"})]:
            with self.subTest(name=name, args=args):
                self.assertFalse(self.call(name, args)["ok"])
        self.service.assert_not_called()

    def test_invalid_arguments_never_reach_transport(self):
        for params in [{"mode": "keyword"}, {"aiQuery": "unused"}, {"mode": "keyword", "aiQuery": " "},
                       {"avgViewsMin": 3, "avgViewsMax": 2}, {"followerMin": True}, {"followerMax": -1}]:
            self.assertFalse(self.call("screen_creators", params)["ok"])
        for ids in ([], ["x"] * 1001, [{"email": "x"}], ["x@example.com"]):
            self.assertFalse(self.call("plan_invite_batch", {"projectId": "p", "creatorIds": ids})["ok"])
        for args in ({"intent": "counter"}, {"intent": "accept", "targetAmount": 42}):
            self.assertFalse(self.call("draft_negotiation", {"threadId": "thr_A", **args})["ok"])
        self.service.assert_not_called()

    def test_filters_combined_and_inclusive(self):
        criteria = {"avgViewsMin": 50000, "avgViewsMax": 50000, "skinTone": "t1", "gender": "female", "language": "en"}
        c = creator("c1", skinTone="t1", gender="female")
        for key, value in [("gender", "male"), ("avgViews", None), ("skinTone", "t2"), ("language", "fr"), ("platform", "other")]:
            self.assertEqual(ab.filter_creators([c, {**c, key: value}], criteria), [c])

    def test_raw_rows_count_and_project_history(self):
        params = {"projectId": "prj_202", "creatorIds": ["c_005", "c_007", "bad", "c_009"] + ["c_001"] * 996}
        rows = self.call("plan_invite_batch", params)["data"]["rows"]
        self.assertEqual(len(rows), 1000)
        self.assertEqual([r["reason"] for r in rows[:5]],
                         ["already_sent", "already_queued", "creator_unavailable", "no_email", None])
        self.assertEqual(rows[-1]["reason"], "duplicate_in_request")
        params["projectId"] = "prj_101"
        self.assertEqual(self.call("plan_invite_batch", params)["data"]["rows"][0]["reason"], "project_expired")

    def test_counter_comes_from_request_and_thread_is_unchanged(self):
        before = json.dumps(self.fx)
        self.cases["counter"]["params"]["targetAmount"] = 6200
        run = self.replay("counter")
        facts = {e["field"]: e["value"] for e in run["decisions"][0]["evidence"]}
        self.assertEqual(facts["quotedTotal"], 7000)
        self.assertIn("6200 CNY", facts["draft"])
        self.assertEqual(run["stop"], "human_review")
        self.cases["counter"]["params"]["targetAmount"] = 6300
        self.assertEqual(json.dumps(self.fx), before)

    def test_invalid_draft_stops(self):
        self.assertEqual(self.replay("alignment")["stop"], "alignment")
        self.cases["counter"]["params"]["currency"] = "USD"
        self.assertEqual(self.replay("counter")["stop"], "currency_mismatch")
        del self.fx["negotiations"][0]["deliverables"]
        self.assertEqual(self.replay("counter")["stop"], "missing_field")

    def test_errors_are_redacted_for_every_tool(self):
        for key, name in [("counter", "draft_negotiation"), ("expired", "plan_invite_batch"), ("quota", "screen_creators")]:
            for status in (401, 403, 429, 500):
                self.service.return_value = {"httpStatus": status, "errorBody": "private text", "retryAfter": "private text"}
                run = self.replay(key)
                self.assertEqual(len(run["trace"]), 1)
                self.assertEqual(run["trace"][0]["tool"], name)
                self.assertNotIn("private text", json.dumps(run))
                self.assertEqual(run["stop"], {429: "http_429", 500: "unavailable"}.get(status, "http_401_403"))

    def test_history_does_not_trigger_a_new_plan(self):
        run = self.replay("followup")
        self.call.assert_not_called()
        self.assertIn("需重试 1", run["summary"])
        queued, skipped, duplicate, drain = run["decisions"]
        self.assertIn("仅已入队", queued["recommended_next_action"])
        for row in (skipped, duplicate):
            self.assertIn("未发送", row["recommended_next_action"])
            self.assertNotIn("已发送", str(row))
        self.assertIn("需重试", drain["recommended_next_action"])
        self.assertNotIn("永久失败", str(drain))

    def test_malformed_receipt_and_unknown_reason_are_isolated(self):
        self.fx["receipts"]["batch_18"].insert(1, {"creatorId": "c", "status": "failed", "reason": "do not echo"})
        run = self.replay("partial")
        self.assertEqual([r["category"] for r in run["decisions"]], ["需补信息", "需补信息", "可推进"])
        self.assertNotIn("do not echo", str(run))

    def test_each_decision_is_evidenced_and_bounded(self):
        for case in self.cases:
            run = self.replay(case)
            self.assertLessEqual(len(run["trace"]), 2)
            self.assertTrue(run["decisions"])
            for row in run["decisions"]:
                self.assertEqual(set(row), {"objectId", "category", "confidence", "blockers", "evidence", "recommended_next_action"})
                self.assertIn(row["category"], ab.CATEGORIES)
                self.assertTrue(row["evidence"])
                self.assertTrue(0 <= row["confidence"] <= 1)
                for evidence in row["evidence"]:
                    self.assertEqual(set(evidence), {"source", "field", "value"})
        self.assertEqual({e[0] for e in self.errors}, {"missing_field", "json_parse", "http_429", "http_401_403"})


class InterfaceTest(unittest.TestCase):
    command = [sys.executable, "-B", ab.__file__]

    def test_documented_schemas_match_tool_discovery(self):
        answer = (FIXTURES.parents[2] / "answer.md").read_text(encoding="utf-8")
        blocks = answer.split("```json\n")[1:]
        schemas = [json.loads(block.split("```", 1)[0]) for block in blocks]
        self.assertEqual(schemas[:3], [spec["inputSchema"] for spec in ab.TOOLS.values()])
        self.assertEqual(schemas[3]["properties"]["category"]["enum"], list(ab.CATEGORIES))

    def test_cli_same_bytes_and_broken_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            report, errors = Path(tmp) / "r", Path(tmp) / "e"
            cmd = self.command + ["--report", report, "--errors", errors]
            outputs = []
            for _ in range(2):
                subprocess.run(cmd, check=True, capture_output=True)
                outputs.append((report.read_bytes(), errors.read_bytes()))
            self.assertEqual(outputs[0], outputs[1])
            bad = Path(tmp) / "broken.json"
            bad.write_text("{", encoding="utf-8")
            result = subprocess.run(cmd + ["--fixtures", bad], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("json_parse", errors.read_text())

    def test_mcp_discovery_call_and_denial_over_stdio(self):
        messages = [{"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                    {"method": "notifications/initialized"}, {"id": 2, "method": "tools/list"}]
        for index, (name, args) in enumerate([("screen_creators", {"region": "JP"}),
                ("plan_invite_batch", {"projectId": "prj_202", "creatorIds": ["c_001"]}),
                ("draft_negotiation", {"threadId": "thr_A", "intent": "reject"}),
                ("submit_invite_batch", {}), ("plan_invite_batch", {"email": "x@example.com"})], 3):
            messages.append({"id": index, "method": "tools/call", "params": {"name": name, "arguments": args}})
        wire = "".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in messages)
        output = subprocess.run(self.command + ["--mcp"], input=wire, text=True, capture_output=True, check=True, timeout=5)
        responses = [json.loads(line)["result"] for line in output.stdout.splitlines()]
        self.assertEqual(responses[0]["protocolVersion"], "2025-06-18")
        self.assertEqual([t["name"] for t in responses[1]["tools"]],
                         ["screen_creators", "plan_invite_batch", "draft_negotiation"])
        self.assertEqual([r["isError"] for r in responses[2:]], [False, False, False, True, True])
        self.assertNotIn("@", output.stdout)


if __name__ == "__main__":
    unittest.main()
