"""Validate the client/model boundaries of one debate round."""

from copy import deepcopy
import json


LABELS = ("product_a", "product_b", "product_c", "product_d")
MAX_OUTPUT_CHARS = 32768
MAX_LINE_CHARS = 4096


class ArenaProtocolError(ValueError):
    pass


def _text(value, field, limit=2000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ArenaProtocolError(f"{field} must be nonempty text of at most {limit} characters")
    return value


def _records(value, field, limit):
    if not isinstance(value, list) or len(value) > limit or any(not isinstance(item, dict) for item in value):
        raise ArenaProtocolError(f"{field} must be an array of at most {limit} objects")
    return value


def validate_arena_request(data, products):
    if not isinstance(data, dict):
        raise ArenaProtocolError("Request must be a JSON object")
    contestants = _records(data.get("contestants"), "contestants", 4)
    if len(contestants) < 2:
        raise ArenaProtocolError("Need 2 to 4 contestants")
    catalog = {product["id"]: product for product in products}
    ids = []
    for item in contestants:
        product_id = item.get("id")
        if not isinstance(product_id, str) or product_id not in catalog or product_id in ids:
            raise ArenaProtocolError("Contestants must have unique IDs from the product catalog")
        ids.append(product_id)
    eliminated = data.get("eliminated_ids", [])
    if (not isinstance(eliminated, list) or len(eliminated) > 2
            or any(not isinstance(item, str) or item not in ids for item in eliminated)
            or len(set(eliminated)) != len(eliminated)):
        raise ArenaProtocolError("eliminated_ids must contain unique contestant IDs")
    phase = data.get("phase", "debate")
    active_count = len(ids) - len(eliminated)
    if phase not in ("debate", "finale"):
        raise ArenaProtocolError("phase must be debate or finale")
    if (phase == "debate" and active_count < 3) or (phase == "finale" and active_count != 2):
        raise ArenaProtocolError("Debate needs 3 or 4 active contestants; finale needs exactly 2")
    round_num = data.get("round", 1)
    if type(round_num) is not int or not 1 <= round_num <= 3:
        raise ArenaProtocolError("round must be an integer from 1 to 3")

    history = []
    for item in _records(data.get("history", []), "history", 80):
        speaker = item.get("speaker")
        if speaker not in ("dm", *LABELS[:len(ids)]):
            raise ArenaProtocolError("Unknown history speaker")
        history.append({"speaker": speaker, "text": _text(item.get("text"), "history.text")})
    signals = []
    for item in _records(data.get("user_signals", []), "user_signals", 60):
        kind = item.get("type")
        if kind not in ("like", "dislike", "dimensional"):
            raise ArenaProtocolError("Unknown feedback type")
        signal = {"type": kind, "context": _text(item.get("context", "偏好"), "feedback.context", 500)}
        if kind == "dimensional":
            signal["value"] = _text(item.get("value"), "feedback.value", 80)
        else:
            product_id = item.get("product_id")
            if product_id not in ids:
                raise ArenaProtocolError("Feedback must reference a contestant")
            signal["product_id"] = product_id
        signals.append(signal)
    profile = data.get("face_profile")
    if profile is not None:
        if not isinstance(profile, dict):
            raise ArenaProtocolError("face_profile must be an object")
        profile = {key: _text(profile[key], f"face_profile.{key}", 100)
                   for key in ("skin_tone", "skin_type", "style_pref", "undertone") if profile.get(key)}
    return {
        # Product facts come from the catalog, never from arbitrary client objects.
        "contestants": [deepcopy(catalog[product_id]) for product_id in ids],
        "eliminated_ids": eliminated.copy(), "phase": phase, "round": round_num,
        "history": history, "user_signals": signals, "face_profile": profile,
    }


class ArenaRoundProtocol:
    """Stream dialogue, but commit one valid decision only after a clean model stop."""

    def __init__(self, data):
        self.active_ids = {item["id"] for item in data["contestants"]} - set(data["eliminated_ids"])
        self.speakers = {"dm"} | {LABELS[index] for index, item in enumerate(data["contestants"])
                                 if item["id"] in self.active_ids}
        self.decision_type = "champion" if data["phase"] == "finale" else "eliminate"
        self.decision = None
        self.event_count = 0

    def consume(self, line):
        if len(line) > MAX_LINE_CHARS:
            raise ArenaProtocolError("Model line exceeded the limit")
        try:
            event = json.loads(line)
        except (ValueError, TypeError) as exc:
            raise ArenaProtocolError("Model returned invalid JSON Lines") from exc
        if not isinstance(event, dict):
            raise ArenaProtocolError("Model event must be an object")
        self.event_count += 1
        if self.event_count > 64 or self.decision is not None:
            raise ArenaProtocolError("Too many events or content after the round decision")
        kind = event.get("type")
        if kind in ("eliminate", "champion"):
            product_id = event.get("product_id")
            if kind != self.decision_type or not isinstance(product_id, str) or product_id not in self.active_ids:
                raise ArenaProtocolError("Model decision is invalid for this phase or contestant")
            self.decision = {"type": kind, "product_id": product_id}
            if kind == "eliminate":
                self.decision["exit_line"] = _text(event.get("exit_line", "好吧，下次再战！"), "exit_line")
            return None
        if kind == "feedback_prompt":
            question = _text(event.get("question"), "question", 500)
            options = event.get("options")
            if not isinstance(options, list) or not 2 <= len(options) <= 5:
                raise ArenaProtocolError("Feedback requires 2 to 5 options")
            return {"type": kind, "question": question,
                    "options": [_text(option, "option", 80) for option in options],
                    "context": _text(event.get("context", question), "context", 500)}
        speaker = event.get("speaker")
        if kind is not None or not isinstance(speaker, str) or speaker not in self.speakers:
            raise ArenaProtocolError("Model returned an unknown or inactive speaker")
        return {"speaker": speaker, "text": _text(event.get("text"), "text")}

    def finish(self, finish_reason):
        if finish_reason != "stop" or self.decision is None:
            raise ArenaProtocolError("Model did not complete a valid round decision")
        return self.decision


def sse_event(event):
    return "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
