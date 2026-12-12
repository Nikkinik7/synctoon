from typing import Any, Dict, Optional


def _resolve_mouth_name(
    data: Dict[str, Any],
    phoneme_name: Optional[str],
    emotion: Any,
) -> str:
    """Safely resolve mouth_name without raising KeyError on missing phonemes/emotions."""
    if not isinstance(data, dict) or not data:
        return "rest"

    candidates = []
    if isinstance(phoneme_name, str) and phoneme_name.strip():
        p = phoneme_name.strip()
        candidates.extend([p, p.upper(), p.lower()])

    candidates.extend(["A", "a", "AA", "aa", "rest", "REST", "MBP", "E", "O"])

    emotion_candidates = []
    if emotion is not None:
        emotion_candidates.append(emotion)
        emotion_candidates.append(str(emotion))
    emotion_candidates.extend([1, "1", "neutral", "default"])

    for cand in candidates:
        entry = data.get(cand)
        if isinstance(entry, dict):
            for emo in emotion_candidates:
                if emo in entry and entry[emo]:
                    return str(entry[emo])
            for val in entry.values():
                if val:
                    return str(val)
        elif isinstance(entry, str) and entry:
            return entry

    for val in data.values():
        if isinstance(val, dict):
            for emo in emotion_candidates:
                if emo in val and val[emo]:
                    return str(val[emo])
            for inner_val in val.values():
                if inner_val:
                    return str(inner_val)
        elif isinstance(val, str) and val:
            return val

    return "rest"


def _format_character_name(raw_char: Any) -> str:
    if isinstance(raw_char, str) and raw_char.strip():
        val = raw_char.strip()
        if val.isdigit():
            return f"character_{val}"
        return val
    if isinstance(raw_char, int) and not isinstance(raw_char, bool):
        return f"character_{raw_char}"
    return "character_1"


def update_assets(response_json: Dict[str, Any]) -> Dict[str, Any]:
    """Populate character_name, mouth_name, and character asset names safely."""
    if not isinstance(response_json, dict):
        return response_json

    words = response_json.get("words")
    if not isinstance(words, list):
        return response_json

    for word in words:
        if not isinstance(word, dict):
            continue

        emotion = word.get("emotion", 1)
        char_name = _format_character_name(
            word.get("character_name") or word.get("character") or response_json.get("character")
        )
        word["character_name"] = char_name

        phonemes = word.get("phonemes")
        if not isinstance(phonemes, list):
            continue

        for phoneme in phonemes:
            if not isinstance(phoneme, dict):
                continue

            p_name = phoneme.get("name") or phoneme.get("phoneme") or phoneme.get("value")
            mouth_name = _resolve_mouth_name(response_json, p_name, emotion)

            phoneme["mouth_name"] = mouth_name
            phoneme["character_name"] = phoneme.get("character_name") or char_name

            details = phoneme.get("details")
            if isinstance(details, dict):
                details["mouth_name"] = mouth_name
                details["character_name"] = details.get("character_name") or char_name
            elif isinstance(details, list):
                for detail in details:
                    if isinstance(detail, dict):
                        detail["mouth_name"] = mouth_name
                        detail["character_name"] = detail.get("character_name") or char_name

    return response_json
