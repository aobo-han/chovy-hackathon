import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# Importing tests never connects to an online model, even on configured machines.
with patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}):
    import server


def chunk(content=None, finish_reason=None, choices=True):
    return SimpleNamespace(choices=[SimpleNamespace(
        delta=SimpleNamespace(content=content), finish_reason=finish_reason
    )] if choices else [])


class FakeStream:
    def __init__(self, chunks):
        self.chunks = chunks
        self.closed = False

    def __iter__(self):
        for item in self.chunks:
            if isinstance(item, Exception):
                raise item
            yield item

    def close(self):
        self.closed = True


class ArenaTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()
        self.payload = {"contestants": server.PRODUCTS[:4], "phase": "debate"}
        self.ids = [item["id"] for item in self.payload["contestants"]]

    def post_stream(self, chunks, payload=None):
        stream = FakeStream(chunks)
        create = unittest.mock.Mock(return_value=stream)
        fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        with patch.object(server, "deepseek_client", fake):
            response = self.client.post("/api/arena/stream", json=payload or self.payload)
            raw = response.get_data(as_text=True)
        frames = [line[6:] for line in raw.splitlines() if line.startswith("data: ")]
        self.assertEqual(frames.count("[DONE]"), 1)
        self.assertTrue(stream.closed)
        return [json.loads(frame) for frame in frames if frame != "[DONE]"], raw, create

    def decision(self, product_id=None, kind="eliminate"):
        return json.dumps({"type": kind, "product_id": product_id or self.ids[0]})

    def assert_fallback_decision(self, events, kind="eliminate"):
        self.assertTrue(any(event.get("type") == "fallback" for event in events))
        decisions = [event for event in events if event.get("type") in ("eliminate", "champion")]
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["type"], kind)
        self.assertIn(decisions[0]["product_id"], self.ids)

    def test_valid_fragmented_jsonl_and_usage_only_chunks(self):
        events, _, create = self.post_stream([
            chunk('{"speaker":"product_a","text":"你'), chunk('好"}\n'), chunk(choices=False),
            chunk(self.decision()), chunk(finish_reason="stop"),
        ])
        self.assertEqual(events[0], {"speaker": "product_a", "text": "你好"})
        self.assertEqual(events[1]["type"], "eliminate")
        self.assertNotIn("max_tokens", create.call_args.kwargs)

    def test_unknown_and_inactive_decisions_fall_back(self):
        cases = [("unknown", self.payload), (self.ids[0], {**self.payload, "eliminated_ids": [self.ids[0]]})]
        for product_id, payload in cases:
            with self.subTest(product_id=product_id):
                events, raw, _ = self.post_stream([chunk(self.decision(product_id) + "\n", "stop")], payload)
                self.assert_fallback_decision(events)
                self.assertNotIn('"product_id": "unknown"', raw)

    def test_phase_mismatch_and_duplicate_decisions_are_never_committed(self):
        for text in (self.decision(kind="champion"), self.decision() + "\n" + self.decision(self.ids[1])):
            with self.subTest(text=text):
                events, _, _ = self.post_stream([chunk(text + "\n", "stop")])
                self.assert_fallback_decision(events)

    def test_truncated_or_failed_round_does_not_leak_pending_decision(self):
        for tail in (chunk(finish_reason="length"), RuntimeError("secret upstream detail")):
            with self.subTest(tail=tail):
                events, raw, _ = self.post_stream([chunk(self.decision() + "\n"), tail])
                self.assert_fallback_decision(events)
                self.assertNotIn("secret upstream detail", raw)

    def test_malformed_missing_and_oversized_output_falls_back(self):
        for text in ("```json", "[]", '{"speaker":"nobody","text":"hi"}',
                     '{"speaker":"dm","text":"hello"}', "x" * 5000, "x" * 33000):
            with self.subTest(text=text[:30]):
                events, _, _ = self.post_stream([chunk(text, "stop")])
                self.assert_fallback_decision(events)

    def test_empty_reasoning_only_response_falls_back(self):
        events, _, _ = self.post_stream([chunk(), chunk(finish_reason="stop")])
        self.assert_fallback_decision(events)

    def test_invalid_feedback_cannot_break_the_frontend(self):
        for options in ("not-an-array", [], [42, "yes"]):
            event = {"type": "feedback_prompt", "question": "重要吗？", "options": options}
            events, _, _ = self.post_stream([chunk(json.dumps(event) + "\n", "stop")])
            self.assert_fallback_decision(events)

    def test_valid_feedback_remains_streamed(self):
        feedback = {"type": "feedback_prompt", "question": "重要吗？", "options": ["是", "否"]}
        events, _, _ = self.post_stream([chunk(json.dumps(feedback) + "\n" + self.decision(), "stop")])
        self.assertEqual(events[0]["options"], ["是", "否"])

    def test_finale_only_selects_one_remaining_champion(self):
        payload = {**self.payload, "phase": "finale", "eliminated_ids": self.ids[:2]}
        events, _, _ = self.post_stream([chunk(self.decision(self.ids[2], "champion"), "stop")], payload)
        self.assertEqual(events, [{"type": "champion", "product_id": self.ids[2]}])

    def test_missing_key_fallback_is_a_complete_round(self):
        with patch.object(server, "deepseek_client", None):
            response = self.client.post("/api/arena/stream", json=self.payload)
            raw = response.get_data(as_text=True)
        self.assertEqual(raw.count("data: [DONE]"), 1)
        events = [json.loads(line[6:]) for line in raw.splitlines() if line.startswith("data: {")]
        self.assert_fallback_decision(events)
        self.assertEqual(response.headers["X-Accel-Buffering"], "no")

    def test_invalid_requests_are_rejected_before_both_model_and_fallback(self):
        invalid = [None, [], {}, {"contestants": []}, {"contestants": [self.payload["contestants"][0]] * 4},
                   {**self.payload, "eliminated_ids": ["unknown"]}, {**self.payload, "phase": "invalid"},
                   {**self.payload, "phase": "finale"}, {**self.payload, "round": True},
                   {**self.payload, "history": [{}]}, {**self.payload, "face_profile": []},
                   {**self.payload, "user_signals": [{"type": "like", "product_id": []}]}]
        for model in (None, object()):
            with patch.object(server, "deepseek_client", model):
                for payload in invalid:
                    with self.subTest(model=model, payload=payload):
                        response = self.client.post("/api/arena/stream", json=payload)
                        self.assertEqual(response.status_code, 400)
                        self.assertEqual(response.json["error"], "invalid_arena_request")

    def test_client_cannot_replace_catalog_product_facts(self):
        payload = {**self.payload, "contestants": [{"id": item, "name": "FAKE FACT"} for item in self.ids]}
        _, _, create = self.post_stream([chunk(self.decision(), "stop")], payload)
        self.assertNotIn("FAKE FACT", create.call_args.kwargs["messages"][1]["content"])

    def test_disconnect_closes_the_upstream_stream(self):
        stream = FakeStream([chunk('{"speaker":"dm","text":"hello"}\n'), chunk(self.decision(), "stop")])
        fake = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_: stream)))
        with patch.object(server, "deepseek_client", fake):
            response = self.client.post("/api/arena/stream", json=self.payload, buffered=False)
            next(iter(response.response))
            response.close()
        self.assertTrue(stream.closed)


if __name__ == "__main__":
    unittest.main()
