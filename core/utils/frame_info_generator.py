from typing import Any, Dict, List


def _safe_int(value: Any, default: int = 0) -> int:
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    if value is None or isinstance(value, bool):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _resolve_character(word_info: List[Dict[str, Any]], response_json: Dict[str, Any]) -> str:
    for item in word_info:
        if isinstance(item, dict):
            char_val = item.get("character_name") or item.get("character")
            if char_val:
                s = str(char_val).strip()
                return f"character_{s}" if s.isdigit() else s

    top_char = response_json.get("character_name") or response_json.get("character")
    if top_char:
        s = str(top_char).strip()
        return f"character_{s}" if s.isdigit() else s

    return "character_1"


def video_frames_info(response_json: Dict[str, Any]) -> Dict[str, Any]:
    """Generate frame-level animation metadata safely from aligned words/phonemes."""
    if not isinstance(response_json, dict):
        return {"frames": []}

    words = response_json.get("words")
    if not isinstance(words, list):
        words = []

    word_info: List[Dict[str, Any]] = [w for w in words if isinstance(w, dict)]
    character = _resolve_character(word_info, response_json)
    response_json["character_name"] = character

    frames: List[Dict[str, Any]] = []
    frame_index = 0

    for w_idx, word in enumerate(word_info):
        char_name = (
            word.get("character_name")
            or word.get("character")
            or character
        )
        char_str = str(char_name).strip()
        if char_str.isdigit():
            char_str = f"character_{char_str}"
        word["character_name"] = char_str

        emotion = word.get("emotion", 1)
        body_action = word.get("body_action", 3)
        eyes_dir = word.get("eyes_direction", "M")
        head_dir = word.get("head_direction") or (
            str(eyes_dir).split("_")[-1] if isinstance(eyes_dir, str) and eyes_dir else "M"
        )
        intensity = _safe_int(word.get("intensity"), 1)
        zoom = _safe_int(word.get("zoom"), 0)
        scr_mode = _safe_int(word.get("screen_mode"), 1)

        phonemes = word.get("phonemes")
        if isinstance(phonemes, list) and phonemes:
            for p_idx, phoneme in enumerate(phonemes):
                if not isinstance(phoneme, dict):
                    continue

                p_char = (
                    phoneme.get("character_name")
                    or phoneme.get("character")
                    or char_str
                )
                p_char_str = str(p_char).strip()
                if p_char_str.isdigit():
                    p_char_str = f"character_{p_char_str}"

                mouth_name = phoneme.get("mouth_name")
                details = phoneme.get("details")
                if not mouth_name and isinstance(details, dict):
                    mouth_name = details.get("mouth_name")
                elif not mouth_name and isinstance(details, list) and details and isinstance(details[0], dict):
                    mouth_name = details[0].get("mouth_name")
                if not mouth_name:
                    mouth_name = "rest"

                start_time = _safe_float(
                    phoneme.get("start", word.get("start", 0.0)),
                    0.0,
                )
                end_time = _safe_float(
                    phoneme.get("end", word.get("end", start_time + 0.08)),
                    start_time + 0.08,
                )
                if end_time < start_time:
                    end_time = start_time

                frame_entry = {
                    "frame": frame_index,
                    "word_index": w_idx,
                    "phoneme_index": p_idx,
                    "word": word.get("word", ""),
                    "phoneme": phoneme.get("name") or phoneme.get("phoneme") or "",
                    "character_name": p_char_str,
                    "mouth_name": str(mouth_name),
                    "emotion": emotion,
                    "body_action": body_action,
                    "eyes_direction": eyes_dir,
                    "head_direction": head_dir,
                    "intensity": intensity,
                    "zoom": zoom,
                    "screen_mode": scr_mode,
                    "start": start_time,
                    "end": end_time,
                }
                phoneme["character_name"] = p_char_str
                phoneme["mouth_name"] = str(mouth_name)
                frames.append(frame_entry)
                frame_index += 1
        else:
            start_time = _safe_float(word.get("start", 0.0), 0.0)
            end_time = _safe_float(word.get("end", start_time + 0.1), start_time + 0.1)
            if end_time < start_time:
                end_time = start_time

            frames.append(
                {
                    "frame": frame_index,
                    "word_index": w_idx,
                    "phoneme_index": 0,
                    "word": word.get("word", ""),
                    "phoneme": "",
                    "character_name": char_str,
                    "mouth_name": "rest",
                    "emotion": emotion,
                    "body_action": body_action,
                    "eyes_direction": eyes_dir,
                    "head_direction": head_dir,
                    "intensity": intensity,
                    "zoom": zoom,
                    "screen_mode": scr_mode,
                    "start": start_time,
                    "end": end_time,
                }
            )
            frame_index += 1

    response_json["frames"] = frames
    response_json["frame_count"] = len(frames)
    return response_json
