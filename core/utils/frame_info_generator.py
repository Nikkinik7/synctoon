from typing import Any, Dict, List

from utils.constants import body_actions, emotions, screen_mode

# Emotions whose mouth set is the "sad" one (mouth/sad/*_s.png). Everything else uses "happy".
SAD_EMOTIONS = {"sad", "worried", "bore"}

DEFAULT_EMOTION = "happy"
DEFAULT_BODY = "explain"
DEFAULT_BACKGROUND = "office"
DEFAULT_DIRECTION = "M"
DEFAULT_MOUTH = "m_b_close"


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


def _lookup(value: Any, table: Dict[int, Any], default: str) -> str:
    """Turn an LLM value into an asset name.

    The LLM returns numbers (e.g. emotion 4, body_action 33, screen_mode 8). Those
    numbers are keys into constants.py. A value that is already a name is kept as-is.
    """
    if isinstance(value, str):
        s = value.strip()
        if s and not s.lstrip("-").isdigit():
            return s
    if isinstance(value, bool):
        return default
    entry = table.get(_safe_int(value, -1))
    if isinstance(entry, dict):
        return str(entry.get("name", default))
    if isinstance(entry, str) and entry:
        return entry
    return default


def emotion_base(value: Any) -> str:
    """Base emotion name, e.g. 4 -> 'bore'."""
    return _lookup(value, emotions, DEFAULT_EMOTION)


def emotion_folder(base: str, intensity: int) -> str:
    """Eyes folder name: 'bore' at intensity 1, 'bore_2' at intensity 2."""
    return f"{base}_2" if intensity >= 2 else base


def body_name(value: Any) -> str:
    return _lookup(value, body_actions, DEFAULT_BODY)


def background_name(value: Any) -> str:
    return _lookup(value, screen_mode, DEFAULT_BACKGROUND)


def mouth_emotion_for(base: str) -> str:
    return "sad" if base in SAD_EMOTIONS else "happy"


def mouth_file_name(raw: Any, mouth_emotion: str) -> str:
    """Viseme file stem with the h/s suffix the mouth folder uses (a_e -> a_e_h)."""
    suffix = "s" if mouth_emotion == "sad" else "h"
    name = str(raw).strip() if raw else ""
    if not name or name.lower() == "rest":
        return f"{DEFAULT_MOUTH}_{suffix}"
    if name.endswith("_h") or name.endswith("_s"):
        name = name[:-2]
    return f"{name}_{suffix}"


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
    """Generate frame-level animation metadata from aligned words/phonemes.

    Every value written to a frame is an asset name (folder or file stem), not a number,
    so frame_generator can load the matching PNG directly.
    """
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
        char_name = word.get("character_name") or word.get("character") or character
        char_str = str(char_name).strip()
        if char_str.isdigit():
            char_str = f"character_{char_str}"
        word["character_name"] = char_str

        # Eyes direction: the LLM gives "M"/"L"/"R" (or "happy_M" on older output).
        raw_eyes = word.get("eyes_direction", DEFAULT_DIRECTION)
        if isinstance(raw_eyes, str) and raw_eyes.strip():
            direction = raw_eyes.strip().split("_")[-1]
        else:
            direction = DEFAULT_DIRECTION
        head_dir = word.get("head_direction") or direction

        intensity = _safe_int(word.get("intensity"), 1)
        base = emotion_base(word.get("emotion", 1))
        emotion = emotion_folder(base, intensity)
        eyes_dir = f"{emotion}_{direction}"
        body = body_name(word.get("body_action", 3))
        background = background_name(word.get("screen_mode"))
        mouth_emo = mouth_emotion_for(base)
        zoom = _safe_int(word.get("zoom"), 0)

        phonemes = word.get("phonemes")
        if isinstance(phonemes, list) and phonemes:
            for p_idx, phoneme in enumerate(phonemes):
                if not isinstance(phoneme, dict):
                    continue

                p_char = phoneme.get("character_name") or phoneme.get("character") or char_str
                p_char_str = str(p_char).strip()
                if p_char_str.isdigit():
                    p_char_str = f"character_{p_char_str}"

                raw_mouth = phoneme.get("mouth_name")
                details = phoneme.get("details")
                if not raw_mouth and isinstance(details, dict):
                    raw_mouth = details.get("mouth_name")
                elif not raw_mouth and isinstance(details, list) and details and isinstance(details[0], dict):
                    raw_mouth = details[0].get("mouth_name")
                mouth_name = mouth_file_name(raw_mouth, mouth_emo)

                start_time = _safe_float(phoneme.get("start", word.get("start", 0.0)), 0.0)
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
                    "mouth_name": mouth_name,
                    "mouth_emotion": mouth_emo,
                    "emotion": emotion,
                    "body_action": body,
                    "eyes_direction": eyes_dir,
                    "head_direction": head_dir,
                    "intensity": intensity,
                    "zoom": zoom,
                    "background": background,
                    "screen_mode": background,
                    "blink": False,
                    "start": start_time,
                    "end": end_time,
                }
                phoneme["character_name"] = p_char_str
                phoneme["mouth_name"] = mouth_name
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
                    "mouth_name": f"{DEFAULT_MOUTH}_{'s' if mouth_emo == 'sad' else 'h'}",
                    "mouth_emotion": mouth_emo,
                    "emotion": emotion,
                    "body_action": body,
                    "eyes_direction": eyes_dir,
                    "head_direction": head_dir,
                    "intensity": intensity,
                    "zoom": zoom,
                    "background": background,
                    "screen_mode": background,
                    "blink": False,
                    "start": start_time,
                    "end": end_time,
                }
            )
            frame_index += 1

    response_json["frames"] = frames
    response_json["frame_count"] = len(frames)
    return response_json
