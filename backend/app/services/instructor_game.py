"""Instructor config and live overlay (rororosi / Fap Instructor task packs)."""
from __future__ import annotations

import json

ALL_TASKS = [
    "doubleStrokes",
    "halvedStrokes",
    "teasingStrokes",
    "accelerationCycles",
    "randomBeat",
    "randomStrokeSpeed",
    "redLightGreenLight",
    "clusterStrokes",
    "gripChallenge",
    "dominant",
    "nondominant",
    "headOnly",
    "shaftOnly",
    "overhandGrip",
    "bothHands",
    "handsOff",
    "bindCockBalls",
    "rubberBands",
    "ballSlaps",
    "squeezeBalls",
    "headPalming",
    "icyHot",
    "toothpaste",
    "breathPlay",
    "scratching",
    "flicking",
    "cbtIce",
    "clothespins",
    "precum",
    "buttplug",
    "rubNipples",
    "nipplesAndStroke",
    "fullStroke",
    "wand",
    "vibratorPlug",
    "cumEating",
    "ropeBinding",
    "pinNipples",
    "pinTongue",
    "pinBalls",
    "ballGag",
    "pushups",
    "jumpingJacks",
    "squats",
    "coldPlunge",
    "coldShower",
    "poseKneel",
    "poseAllFours",
    "poseBentOver",
    "poseHandsHead",
    "posePresent",
    "poseFaceDown",
]
TASK_SET = set(ALL_TASKS)
EDGE_FAIL_IDS = [
    "ice",
    "paperclips",
    "ballSlaps",
    "squeezeBalls",
    "rubberBands",
    "pinNipples",
    "pinTongue",
    "pinBalls",
    "flick",
    "scratch",
    "icyHot",
    "toothpaste",
    "coldSpoon",
    "cockSlap",
    "ballStretch",
    "nipplePinch",
    "kneel",
    "handsOnHead",
    "breath",
    "corner",
    "iceNipples",
    "slapThighs",
]
EDGE_FAIL_SET = set(EDGE_FAIL_IDS)
DEFAULT_TASKS = ["fullStroke"]
MEDIA_KINDS = ["picture", "gif", "video"]
STYLES = {"dominant", "nondominant", "headOnly", "shaftOnly", "overhandGrip", "bothHands", "handsOff", "fullStroke"}
DEFAULT_PACKS = {
    "speed": True,
    "edge": True,
    "grip": True,
    "hands_off": True,
    "cei": False,
    "anal": False,
}
PACK_TO_TASKS = {
    "speed": ["doubleStrokes", "halvedStrokes", "teasingStrokes", "randomStrokeSpeed", "accelerationCycles"],
    "edge": ["redLightGreenLight", "clusterStrokes"],
    "grip": ["gripChallenge"],
    "hands_off": ["handsOff"],
    "cei": ["precum"],
    "anal": ["buttplug"],
}

DEFAULT_CONFIG = {
    "locked": False,
    "duration_min": 5,
    "duration_max": 15,
    "warmup_min": 2,
    "slide_duration": 10,
    "action_frequency": 30,
    "stroke_min": 0.25,
    "stroke_max": 4.0,
    "bpm_min": 15,
    "bpm_max": 240,
    "orgasm": "permit",
    "finale_orgasm": 100,
    "finale_denied": 0,
    "finale_ruined": 0,
    "post_orgasm_torture": False,
    "pot_min": 10,
    "pot_max": 90,
    "ruins_min": 0,
    "ruins_max": 0,
    "edge_cooldown": 10,
    "ruin_cooldown": 20,
    "minimum_edges": 0,
    "edge_frequency": 10,
    "orgasms_min": 1,
    "orgasms_max": 1,
    "grip_adjustments": True,
    "initial_grip": 3,
    "grips": [0, 1, 2, 3, 4, 5, 6],
    "default_style": "fullStroke",
    "media_kinds": list(MEDIA_KINDS),
    "tasks": list(DEFAULT_TASKS),
    "packs": dict(DEFAULT_PACKS),
    "playlists": [],
    "media_tags": [],
    "include_chat_vault": False,
    "hide_settings": True,
    "allow_milking": False,
    "milking_min": 60,
    "milking_max": 180,
    "opening_milk_sec": 0,
    "edge_limit_sec": 60,
    "edge_hold_sec": 10,
    "edge_fail_sec": 20,
    "edge_failures": ["ice", "paperclips", "ballSlaps"],
    "breath_sec": 20,
    "exercise_reps": 20,
    "cold_plunge_sec": 30,
    "cold_shower_sec": 60,
    "pose_sec": 45,
    "orgasm_choice": "all",
    "sm_custom": "",
    "ending_marbles": [],
}

DEFAULT_LIVE = {
    "paused": False,
    "red_light": False,
    "lock_input": False,
    "force_end": False,
    "mute": False,
    "session_id": "",
    "media_keys": [],
    "media_index": 0,
    "media_seq": 0,
    "media_until": 0,
    "media_loops": 0,
    "replay_seq": 0,
    "beat_speed": 1.0,
    "playing": False,
    "sub_ready": False,
    "sub_away": False,
    "cooldown": False,
    "opener_done": False,
    "game_remain_ms": 0,
    "command": None,
    "command_event": None,
    "want_camera": False,
    "want_dom_camera": False,
    "camera_device_id": "",
    "cameras": [],
    "recording": "off",
    "beat_epoch_ms": 0,
    "invite": False,
    "grip": None,
    "script_text": "",
    "script_stroke": True,
    "belt": None,
    "last_game": None,
}

ORGASM_MODES = {"deny", "ruin", "permit", "random"}


def _int(value, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default


def _float(value, default: float, lo: float, hi: float) -> float:
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return default


def _tasks_from_packs(packs: dict) -> list[str]:
    out: list[str] = []
    for name, enabled in (packs or {}).items():
        if enabled:
            out.extend(PACK_TO_TASKS.get(name, []))
    seen: set[str] = set()
    uniq = []
    for item in out:
        if item not in seen:
            seen.add(item)
            uniq.append(item)
    return uniq or list(DEFAULT_TASKS)


def parse_config(raw: str | None) -> dict:
    data = dict(DEFAULT_CONFIG)
    data["packs"] = dict(DEFAULT_PACKS)
    data["tasks"] = list(DEFAULT_TASKS)
    data["media_kinds"] = list(MEDIA_KINDS)
    data["grips"] = list(DEFAULT_CONFIG["grips"])
    data["edge_failures"] = list(DEFAULT_CONFIG["edge_failures"])
    data["ending_marbles"] = []
    try:
        parsed = json.loads(raw or "") if raw else {}
    except json.JSONDecodeError:
        parsed = {}
    if not isinstance(parsed, dict):
        return data
    if isinstance(parsed.get("locked"), bool):
        data["locked"] = parsed["locked"]
    for key in (
        "duration_min",
        "duration_max",
        "warmup_min",
        "slide_duration",
        "action_frequency",
        "finale_orgasm",
        "finale_denied",
        "finale_ruined",
        "pot_min",
        "pot_max",
        "ruins_min",
        "ruins_max",
        "edge_cooldown",
        "ruin_cooldown",
        "minimum_edges",
        "edge_frequency",
        "orgasms_min",
        "orgasms_max",
        "initial_grip",
        "bpm_min",
        "bpm_max",
        "milking_min",
        "milking_max",
        "opening_milk_sec",
        "edge_limit_sec",
        "edge_hold_sec",
        "edge_fail_sec",
        "breath_sec",
        "exercise_reps",
        "cold_plunge_sec",
        "cold_shower_sec",
        "pose_sec",
    ):
        if parsed.get(key) is not None:
            data[key] = parsed[key]
    for key in ("stroke_min", "stroke_max"):
        if parsed.get(key) is not None:
            data[key] = parsed[key]
    orgasm = str(parsed.get("orgasm") or data["orgasm"]).strip().lower()
    if orgasm in ORGASM_MODES:
        data["orgasm"] = orgasm
    style = str(parsed.get("default_style") or data["default_style"]).strip()
    if style in STYLES:
        data["default_style"] = style
    for key in ("grip_adjustments", "post_orgasm_torture", "include_chat_vault", "allow_milking", "hide_settings"):
        if isinstance(parsed.get(key), bool):
            data[key] = parsed[key]
    data["grip_adjustments"] = True
    choice = str(parsed.get("orgasm_choice") or data["orgasm_choice"]).strip().lower()
    data["orgasm_choice"] = choice if choice in {"all", "one_pot"} else "all"
    if isinstance(parsed.get("sm_custom"), str):
        data["sm_custom"] = parsed["sm_custom"].strip()[:80]
    raw_grips = parsed.get("grips")
    if isinstance(raw_grips, list):
        cleaned_grips: list[int] = []
        for item in raw_grips:
            try:
                grip = int(item)
            except (TypeError, ValueError):
                continue
            if 0 <= grip <= 6 and grip not in cleaned_grips:
                cleaned_grips.append(grip)
        data["grips"] = cleaned_grips or [3]
    fails = parsed.get("edge_failures")
    if isinstance(fails, list):
        data["edge_failures"] = [str(item) for item in fails if str(item) in EDGE_FAIL_SET][:24]
    endings = parsed.get("ending_marbles")
    if isinstance(endings, list):
        data["ending_marbles"] = [str(item) for item in endings if str(item) in {"O", "D", "R"}][:12]
    packs = parsed.get("packs")
    if isinstance(packs, dict):
        for name in DEFAULT_PACKS:
            if isinstance(packs.get(name), bool):
                data["packs"][name] = packs[name]
    tasks = parsed.get("tasks")
    if isinstance(tasks, list):
        data["tasks"] = [str(item) for item in tasks if str(item) in TASK_SET][:80]
    elif packs:
        data["tasks"] = _tasks_from_packs(data["packs"])
    kinds = parsed.get("media_kinds")
    if isinstance(kinds, list):
        data["media_kinds"] = [k for k in kinds if k in MEDIA_KINDS][:3] or list(MEDIA_KINDS)
    lists = parsed.get("playlists")
    if isinstance(lists, list):
        data["playlists"] = [str(item).strip() for item in lists if str(item).strip()][:80]
    raw_tags = parsed.get("media_tags")
    if isinstance(raw_tags, list):
        cleaned_tags: list[str] = []
        seen_tags: set[str] = set()
        for item in raw_tags:
            label = str(item or "").strip()
            key = label.lower()
            if not label or key in seen_tags:
                continue
            seen_tags.add(key)
            cleaned_tags.append(label[:80])
        data["media_tags"] = cleaned_tags[:80]

    data["duration_min"] = _int(data["duration_min"], 5, 1, 180)
    data["duration_max"] = _int(data.get("duration_max", data["duration_min"]), 15, data["duration_min"], 180)
    data["warmup_min"] = _int(data["warmup_min"], 2, 0, 30)
    data["slide_duration"] = _int(data["slide_duration"], 10, 3, 120)
    data["action_frequency"] = _int(data["action_frequency"], 30, 0, 600)
    data["edge_cooldown"] = _int(data["edge_cooldown"], 10, 0, 600)
    data["ruin_cooldown"] = _int(data["ruin_cooldown"], 20, 0, 600)
    data["minimum_edges"] = _int(data["minimum_edges"], 0, 0, 100)
    data["edge_frequency"] = _int(data["edge_frequency"], 10, 0, 100)
    data["ruins_min"] = _int(data["ruins_min"], 0, 0, 20)
    data["ruins_max"] = _int(data["ruins_max"], 0, data["ruins_min"], 20)
    data["pot_min"] = _int(data["pot_min"], 10, 0, 600)
    data["pot_max"] = _int(data["pot_max"], 90, data["pot_min"], 600)
    data["orgasms_min"] = _int(data["orgasms_min"], 1, 0, 10)
    data["orgasms_max"] = _int(data["orgasms_max"], 1, data["orgasms_min"], 10)
    data["initial_grip"] = _int(data["initial_grip"], 3, 0, 6)
    data["milking_min"] = _int(data["milking_min"], 60, 10, 900)
    data["milking_max"] = _int(data["milking_max"], 180, data["milking_min"], 900)
    data["opening_milk_sec"] = _int(data["opening_milk_sec"], 0, 0, 900)
    data["edge_limit_sec"] = _int(data["edge_limit_sec"], 60, 0, 600)
    data["edge_hold_sec"] = _int(data["edge_hold_sec"], 10, 0, 600)
    data["edge_fail_sec"] = _int(data["edge_fail_sec"], 20, 5, 300)
    data["breath_sec"] = _int(data["breath_sec"], 20, 5, 180)
    data["exercise_reps"] = _int(data["exercise_reps"], 20, 1, 200)
    if parsed.get("cold_plunge_sec") is None and parsed.get("cold_plunge_min") is not None:
        data["cold_plunge_sec"] = _int(parsed.get("cold_plunge_min"), 1, 1, 30) * 60
    if parsed.get("cold_shower_sec") is None and parsed.get("cold_shower_min") is not None:
        data["cold_shower_sec"] = _int(parsed.get("cold_shower_min"), 3, 1, 30) * 60
    data["cold_plunge_sec"] = _int(data["cold_plunge_sec"], 30, 1, 600)
    data["cold_shower_sec"] = _int(data["cold_shower_sec"], 60, 1, 600)
    data["pose_sec"] = _int(data["pose_sec"], 45, 5, 600)
    if data["initial_grip"] not in data["grips"]:
        data["initial_grip"] = data["grips"][0]
    data["finale_orgasm"] = _int(data["finale_orgasm"], 100, 0, 100)
    data["finale_denied"] = _int(data["finale_denied"], 0, 0, 100)
    data["finale_ruined"] = _int(data["finale_ruined"], 0, 0, 100)
    finale_in_payload = any(key in parsed for key in ("finale_orgasm", "finale_denied", "finale_ruined"))
    if not finale_in_payload:
        if data["orgasm"] == "deny":
            data["finale_orgasm"], data["finale_denied"], data["finale_ruined"] = 0, 100, 0
        elif data["orgasm"] == "ruin":
            data["finale_orgasm"], data["finale_denied"], data["finale_ruined"] = 0, 0, 100
        elif data["orgasm"] == "permit":
            data["finale_orgasm"], data["finale_denied"], data["finale_ruined"] = 100, 0, 0
        elif data["orgasm"] == "random":
            data["finale_orgasm"], data["finale_denied"], data["finale_ruined"] = 34, 33, 33
    total = data["finale_orgasm"] + data["finale_denied"] + data["finale_ruined"]
    if total != 100 and finale_in_payload:
        # keep entered values scaled
        if total <= 0:
            data["finale_orgasm"], data["finale_denied"], data["finale_ruined"] = 100, 0, 0
        else:
            data["finale_orgasm"] = int(round(100 * data["finale_orgasm"] / total))
            data["finale_denied"] = int(round(100 * data["finale_denied"] / total))
            data["finale_ruined"] = max(0, 100 - data["finale_orgasm"] - data["finale_denied"])

    if parsed.get("stroke_min") is None and parsed.get("bpm_min") is not None:
        data["stroke_min"] = _int(parsed["bpm_min"], 40, 20, 200) / 60.0
    if parsed.get("stroke_max") is None and parsed.get("bpm_max") is not None:
        data["stroke_max"] = _int(parsed["bpm_max"], 120, 20, 240) / 60.0
    data["stroke_min"] = _float(data["stroke_min"], 0.25, 0.1, 8.0)
    data["stroke_max"] = _float(data["stroke_max"], 4.0, data["stroke_min"], 8.0)
    data["bpm_min"] = max(20, min(240, int(round(data["stroke_min"] * 60))))
    data["bpm_max"] = max(data["bpm_min"], min(240, int(round(data["stroke_max"] * 60))))
    return data


def parse_live(raw: str | None) -> dict:
    data = dict(DEFAULT_LIVE)
    data["media_keys"] = []
    data["cameras"] = []
    try:
        parsed = json.loads(raw or "") if raw else {}
    except json.JSONDecodeError:
        parsed = {}
    if not isinstance(parsed, dict):
        return data
    for key in ("paused", "red_light", "lock_input", "force_end", "mute", "playing", "sub_ready", "sub_away", "cooldown", "opener_done", "invite", "script_stroke"):
        if isinstance(parsed.get(key), bool):
            data[key] = parsed[key]
    if parsed.get("grip") is not None:
        data["grip"] = _int(parsed.get("grip"), 3, 0, 6)
    if isinstance(parsed.get("session_id"), str):
        data["session_id"] = parsed["session_id"][:64]
    if isinstance(parsed.get("media_keys"), list):
        data["media_keys"] = [str(item)[:240] for item in parsed["media_keys"]][:500]
    for key in ("media_index", "media_seq", "media_until", "replay_seq"):
        if parsed.get(key) is not None:
            data[key] = _int(parsed[key], data[key], 0, 10_000_000_000)
    if parsed.get("media_loops") is not None:
        data["media_loops"] = _int(parsed["media_loops"], 0, 0, 99)
    if parsed.get("game_remain_ms") is not None:
        data["game_remain_ms"] = _int(parsed["game_remain_ms"], 0, 0, 20_000_000)
    if parsed.get("beat_speed") is not None:
        data["beat_speed"] = _float(parsed["beat_speed"], data["beat_speed"], 0.1, 8.0)
    if isinstance(parsed.get("script_text"), str):
        data["script_text"] = parsed["script_text"].strip()[:160]
    if isinstance(parsed.get("belt"), dict):
        data["belt"] = parsed["belt"]
    if isinstance(parsed.get("last_game"), dict):
        data["last_game"] = parsed["last_game"]
    cmd = parsed.get("command")
    if isinstance(cmd, dict) and str(cmd.get("type") or "") in {"edge", "ruin", "orgasm", "task"}:
        data["command"] = {
            "type": str(cmd.get("type")),
            "id": str(cmd.get("id") or "")[:64],
            "task": str(cmd.get("task") or "")[:40],
            "label": str(cmd.get("label") or "")[:120],
            "deadline_ms": _int(cmd.get("deadline_ms"), 0, 0, 10_000_000_000_000),
            "issued_ms": _int(cmd.get("issued_ms"), 0, 0, 10_000_000_000_000),
        }
    elif cmd is None:
        data["command"] = None
    evt = parsed.get("command_event")
    if isinstance(evt, dict) and evt.get("type") in {"completed", "failed", "timeout"}:
        data["command_event"] = {
            "type": evt["type"],
            "command_type": str(evt.get("command_type") or "")[:16],
            "at_ms": _int(evt.get("at_ms"), 0, 0, 10_000_000_000_000),
            "message": str(evt.get("message") or "")[:240],
        }
    elif evt is None:
        data["command_event"] = None
    if isinstance(parsed.get("want_camera"), bool):
        data["want_camera"] = parsed["want_camera"]
    if isinstance(parsed.get("want_dom_camera"), bool):
        data["want_dom_camera"] = parsed["want_dom_camera"]
    if isinstance(parsed.get("camera_device_id"), str):
        data["camera_device_id"] = parsed["camera_device_id"][:120]
    rec = str(parsed.get("recording") or "off").strip().lower()
    if rec in {"off", "sub", "domme", "both"}:
        data["recording"] = rec
    if parsed.get("beat_epoch_ms") is not None:
        data["beat_epoch_ms"] = _int(parsed["beat_epoch_ms"], 0, 0, 10_000_000_000_000)
    cams = parsed.get("cameras")
    if isinstance(cams, list):
        cleaned = []
        for item in cams[:12]:
            if isinstance(item, dict) and item.get("id"):
                cleaned.append({
                    "id": str(item.get("id") or "")[:120],
                    "label": str(item.get("label") or "Camera")[:80],
                })
        data["cameras"] = cleaned
    return data


def media_key(item: dict) -> str:
    vault_id = item.get("vault_id")
    if vault_id:
        return f"vault:{vault_id}"
    playlist = str(item.get("playlist") or "")
    name = str(item.get("name") or "")
    return f"{playlist}::{name}"


def init_live_session(
    dynamic,
    *,
    session_id: str,
    media_keys: list[str],
    beat_speed: float,
    slide_duration: int,
) -> dict:
    import time

    now_ms = int(time.time() * 1000)
    slide_ms = max(3000, int(slide_duration) * 1000)
    payload = {
        "paused": True,
        "red_light": False,
        "lock_input": False,
        "force_end": False,
        "mute": False,
        "session_id": session_id,
        "media_keys": media_keys,
        "media_index": 0,
        "media_seq": 1,
        "media_until": now_ms + slide_ms,
        "media_loops": 0,
        "replay_seq": 0,
        "beat_speed": beat_speed,
        "playing": False,
        "sub_ready": False,
        "command": None,
        "command_event": None,
        "beat_epoch_ms": now_ms,
        "recording": "off",
        "want_camera": False,
        "want_dom_camera": False,
    }
    dynamic.instructor_live = json.dumps(parse_live(json.dumps(payload)))
    return parse_live(dynamic.instructor_live)


def advance_live_media(dynamic, *, now_ms: int | None = None) -> dict:
    import time

    current = parse_live(getattr(dynamic, "instructor_live", None))
    keys = current.get("media_keys") or []
    if len(keys) < 2:
        current["media_loops"] = 0
        dynamic.instructor_live = json.dumps(current)
        return current
    start = int(current.get("media_index") or 0) % len(keys)
    current_key = str(keys[start])
    idx = start
    moved = False
    for _ in range(len(keys) - 1):
        idx = (idx + 1) % len(keys)
        if str(keys[idx]) != current_key:
            moved = True
            break
    if not moved:
        current["media_loops"] = 0
        dynamic.instructor_live = json.dumps(current)
        return current
    current["media_index"] = idx
    current["media_seq"] = int(current.get("media_seq") or 0) + 1
    ts = now_ms if now_ms is not None else int(time.time() * 1000)
    current["media_until"] = ts + 10_000
    current["media_loops"] = 0
    dynamic.instructor_live = json.dumps(current)
    return current


def merge_live(dynamic, payload: dict) -> dict:
    current = parse_live(getattr(dynamic, "instructor_live", None))
    for key in ("paused", "red_light", "lock_input", "force_end", "mute", "playing", "sub_ready", "sub_away", "cooldown", "opener_done", "invite", "script_stroke"):
        if payload.get(key) is not None:
            current[key] = bool(payload[key])
    if payload.get("force_end"):
        current["cooldown"] = False
    if payload.get("game_remain_ms") is not None:
        current["game_remain_ms"] = _int(payload["game_remain_ms"], 0, 0, 20_000_000)
    if payload.get("force_end"):
        current["invite"] = False
    if payload.get("session_id") is not None:
        current["session_id"] = str(payload.get("session_id") or "")[:64]
    if payload.get("beat_speed") is not None:
        current["beat_speed"] = _float(payload["beat_speed"], current["beat_speed"], 0.1, 8.0)
    if payload.get("grip") is not None:
        current["grip"] = _int(payload["grip"], 3, 0, 6)
    if payload.get("media_loops") is not None:
        current["media_loops"] = _int(payload["media_loops"], 0, 0, 99)
    if payload.get("media_index") is not None:
        keys = current.get("media_keys") or []
        idx = _int(payload["media_index"], 0, 0, max(0, len(keys) - 1))
        if keys:
            current["media_index"] = idx
            current["media_seq"] = int(current.get("media_seq") or 0) + 1
            current["media_loops"] = 0
    if payload.get("media_until") is not None:
        current["media_until"] = _int(payload["media_until"], current["media_until"], 0, 10_000_000_000_000)
    if payload.get("consume_loop"):
        left = int(current.get("media_loops") or 0)
        if left > 0:
            current["media_loops"] = left - 1
            current["replay_seq"] = int(current.get("replay_seq") or 0) + 1
        dynamic.instructor_live = json.dumps(current)
        return current
    if payload.get("advance_media"):
        import time

        expect = payload.get("expect_seq")
        if expect is not None and int(expect) != int(current.get("media_seq") or 0):
            dynamic.instructor_live = json.dumps(current)
            return current
        current["media_loops"] = 0
        dynamic.instructor_live = json.dumps(current)
        return advance_live_media(dynamic, now_ms=int(time.time() * 1000))
    if "command" in payload:
        cmd = payload.get("command")
        if cmd is None:
            current["command"] = None
        elif isinstance(cmd, dict) and str(cmd.get("type") or "") in {"edge", "ruin", "orgasm", "task"}:
            current["command"] = {
                "type": str(cmd.get("type")),
                "id": str(cmd.get("id") or "")[:64],
                "task": str(cmd.get("task") or "")[:40],
                "label": str(cmd.get("label") or "")[:120],
                "deadline_ms": _int(cmd.get("deadline_ms"), 0, 0, 10_000_000_000_000),
                "issued_ms": _int(cmd.get("issued_ms"), 0, 0, 10_000_000_000_000),
            }
            current["command_event"] = None
    if payload.get("command_ack"):
        cmd = current.get("command") or {}
        current["command_event"] = {
            "type": "completed",
            "command_type": str(cmd.get("type") or ""),
            "at_ms": payload.get("at_ms") or 0,
            "message": str(payload.get("message") or "Sub acknowledged.")[:240],
        }
        current["command"] = None
    if payload.get("command_failed"):
        cmd = current.get("command") or {}
        current["command_event"] = {
            "type": "failed" if payload.get("reason") == "timeout" else "failed",
            "command_type": str(cmd.get("type") or ""),
            "at_ms": payload.get("at_ms") or 0,
            "message": str(payload.get("message") or "Sub did not comply in time.")[:240],
        }
        current["command"] = None
    if payload.get("clear_command_event"):
        current["command_event"] = None
    if payload.get("script_text") is not None:
        current["script_text"] = str(payload.get("script_text") or "").strip()[:160]
    if isinstance(payload.get("belt"), dict):
        raw_items = payload["belt"].get("items") if isinstance(payload["belt"].get("items"), list) else []
        items = []
        for item in raw_items[:16]:
            if not isinstance(item, dict):
                continue
            items.append({
                "id": str(item.get("id") or "")[:24],
                "key": str(item.get("key") or "")[:32],
                "label": str(item.get("label") or "")[:48],
                "stroke": bool(item.get("stroke")),
                "color": str(item.get("color") or "")[:16],
                "seconds": _int(item.get("seconds"), 0, 0, 600),
            })
        hold = str(payload["belt"].get("hold") or "")[:12]
        if hold not in {"", "start", "run", "fail", "end"}:
            hold = ""
        phase = str(payload["belt"].get("phase") or "")[:8]
        if phase not in {"", "drop", "wait", "run", "ride"}:
            phase = ""
        current["belt"] = {
            "rev": _int(payload["belt"].get("rev"), 0, 0, 1_000_000),
            "index": _int(payload["belt"].get("index"), 0, 0, 16),
            "hold": hold,
            "phase": phase,
            "items": items,
        }
    if isinstance(payload.get("last_game"), dict):
        raw = payload["last_game"]
        current["last_game"] = {
            "edges": _int(raw.get("edges"), 0, 0, 999),
            "ruins": _int(raw.get("ruins"), 0, 0, 999),
            "orgasms": _int(raw.get("orgasms"), 0, 0, 999),
            "tap_out": bool(raw.get("tap_out")),
            "seconds": _int(raw.get("seconds"), 0, 0, 100000),
            "ended_from_page": bool(raw.get("ended_from_page")),
        }
    if payload.get("force_end"):
        if isinstance(current.get("belt"), dict):
            current["belt"]["hold"] = "end"
    if payload.get("want_camera") is not None:
        current["want_camera"] = bool(payload["want_camera"])
    if payload.get("want_dom_camera") is not None:
        current["want_dom_camera"] = bool(payload["want_dom_camera"])
    if payload.get("camera_device_id") is not None:
        current["camera_device_id"] = str(payload.get("camera_device_id") or "")[:120]
    if payload.get("recording") is not None:
        rec = str(payload.get("recording") or "off").strip().lower()
        current["recording"] = rec if rec in {"off", "sub", "domme", "both"} else "off"
    if payload.get("beat_epoch_ms") is not None:
        current["beat_epoch_ms"] = _int(payload["beat_epoch_ms"], 0, 0, 10_000_000_000_000)
    if payload.get("beat_speed") is not None and payload.get("beat_epoch_ms") is None:
        import time
        current["beat_epoch_ms"] = int(time.time() * 1000)
    if payload.get("cameras") is not None and isinstance(payload.get("cameras"), list):
        cleaned = []
        for item in payload["cameras"][:12]:
            if isinstance(item, dict) and item.get("id"):
                cleaned.append({
                    "id": str(item.get("id") or "")[:120],
                    "label": str(item.get("label") or "Camera")[:80],
                })
        current["cameras"] = cleaned
    dynamic.instructor_live = json.dumps(current)
    return current


def save_live(dynamic, payload: dict) -> dict:
    return merge_live(dynamic, payload)


def save_config(dynamic, payload: dict) -> dict:
    current = parse_config(getattr(dynamic, "instructor_config", None))
    incoming = {k: v for k, v in payload.items() if v is not None}
    packs = incoming.pop("packs", None)
    tasks = incoming.pop("tasks", None)
    kinds = incoming.pop("media_kinds", None)
    current.update(incoming)
    if packs is not None:
        merged = dict(current["packs"])
        for name in DEFAULT_PACKS:
            if isinstance(packs.get(name), bool):
                merged[name] = packs[name]
        current["packs"] = merged
        if tasks is None:
            current["tasks"] = _tasks_from_packs(merged)
    if tasks is not None:
        current["tasks"] = tasks
    if kinds is not None:
        current["media_kinds"] = kinds
    current = parse_config(json.dumps(current))
    dynamic.instructor_config = json.dumps(current)
    return current
