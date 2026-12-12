import csv
import glob
import json
import os
from typing import Any, Dict, List, Optional

from PIL import Image, ImageOps

from image_manager.CharacterManager import CharacterManager

base_path = "./images/characters"
metadata_file = "./images/metadata/metadata.json"
manager = CharacterManager(base_path, metadata_file)

frame_data: Dict[str, Any] = {"key_counter": {}, "frame_key": {}}
mypath = "./video_frames"
os.makedirs(mypath, exist_ok=True)

for each_file in os.listdir(mypath):
    key_name = each_file.split(".")[0]
    if key_name:
        frame_data["key_counter"][key_name] = 1

# Used only when a row points at an asset that does not exist for that character.
SAFE_DEFAULTS: Dict[str, str] = {
    "Emotion": "happy",
    "Eyes_Direction": "happy_M",
    "Body": "explain",
    "Background": "office",
    "Mouth_Emotion": "happy",
    "Mouth_Name": "m_b_close_h",
    "Head_Direction": "M",
}

FIELDNAMES = [
    "Frame",
    "Character",
    "Emotion",
    "Body",
    "Head_Direction",
    "Eyes_Direction",
    "Background",
    "Mouth_Emotion",
    "Mouth_Name",
    "Zoom",
    "Blink",
]


def _safe_int(value: Any, default: int = 0) -> int:
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _safe_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    s = str(value).strip().lower()
    if s in ("true", "1", "yes", "y"):
        return True
    if s in ("false", "0", "no", "n", ""):
        return False
    return default


def _find_latest_output_json() -> Optional[str]:
    candidates: List[str] = []
    for pattern in (
        "output_test.json",
        os.path.join("build", "*", "output_test.json"),
        os.path.join("build", "**", "output_test.json"),
        os.path.join("..", "build", "*", "output_test.json"),
    ):
        candidates.extend(glob.glob(pattern, recursive=True))
    existing = [p for p in candidates if os.path.isfile(p)]
    if not existing:
        return None
    existing.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return existing[0]


def _build_rows_from_json(data: Any) -> List[Dict[str, Any]]:
    """Build CSV-style rows from frames written by frame_info_generator.video_frames_info.

    Values are already asset names there, so they are copied as they are.
    """
    rows: List[Dict[str, Any]] = []
    if not isinstance(data, dict):
        return rows

    raw_frames = data.get("frames")
    if not isinstance(raw_frames, list) or not raw_frames:
        return rows

    for idx, fr in enumerate(raw_frames):
        if not isinstance(fr, dict):
            continue
        rows.append(
            {
                "Frame": fr.get("frame", idx),
                "Character": str(fr.get("character_name") or fr.get("character") or "character_1"),
                "Emotion": str(fr.get("emotion") or SAFE_DEFAULTS["Emotion"]),
                "Body": str(fr.get("body_action") or SAFE_DEFAULTS["Body"]),
                "Head_Direction": str(fr.get("head_direction") or "M"),
                "Eyes_Direction": str(fr.get("eyes_direction") or SAFE_DEFAULTS["Eyes_Direction"]),
                "Background": str(fr.get("background") or SAFE_DEFAULTS["Background"]),
                "Mouth_Emotion": str(fr.get("mouth_emotion") or SAFE_DEFAULTS["Mouth_Emotion"]),
                "Mouth_Name": str(fr.get("mouth_name") or SAFE_DEFAULTS["Mouth_Name"]),
                "Zoom": _safe_int(fr.get("zoom"), 0),
                "Blink": _safe_bool(fr.get("blink"), False),
            }
        )
    return rows




def _ensure_csv_exists(csv_file: str) -> str:
    if os.path.isfile(csv_file):
        return csv_file

    for alt in glob.glob(os.path.join("build", "*", "video_frames_info.csv")):
        if os.path.isfile(alt):
            return alt

    json_path = _find_latest_output_json()
    if not json_path:
        raise RuntimeError(
            "No output_test.json found under build/. Run core.py first, or check that it finished."
        )

    print(f"[FRAME_GEN] Generating '{csv_file}' from '{json_path}'...")
    with open(json_path, "r", encoding="utf-8") as f:
        rows = _build_rows_from_json(json.load(f))

    if not rows:
        raise RuntimeError(
            f"{json_path} has no 'frames' list. core.py did not write frame data; "
            "check frame_info_generator.video_frames_info."
        )

    out_dir = os.path.dirname(csv_file)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(csv_file, "w", newline="", encoding="utf-8") as out_csv:
        writer = csv.DictWriter(out_csv, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    print(f"[FRAME_GEN] Wrote '{csv_file}' ({len(rows)} rows).")
    return csv_file


def _values_from_row(row: Dict[str, Any]) -> Dict[str, Any]:
    emotion = str(row.get("Emotion") or SAFE_DEFAULTS["Emotion"])
    return {
        "character": str(row.get("Character") or "character_1"),
        "emotion": emotion,
        "body": str(row.get("Body") or SAFE_DEFAULTS["Body"]),
        "head_direction": str(row.get("Head_Direction") or SAFE_DEFAULTS["Head_Direction"]),
        "eyes_direction": str(row.get("Eyes_Direction") or SAFE_DEFAULTS["Eyes_Direction"]),
        "background": str(row.get("Background") or SAFE_DEFAULTS["Background"]),
        "mouth_emotion": str(row.get("Mouth_Emotion") or emotion),
        "mouth_name": str(row.get("Mouth_Name") or SAFE_DEFAULTS["Mouth_Name"]),
        "zoom": _safe_int(row.get("Zoom"), 0),
        "blink": _safe_bool(row.get("Blink"), False),
    }


def _render(values: Dict[str, Any]):
    image, _metadata = manager.get_character(
        Character=values["character"],
        Emotion=values["emotion"],
        Body=values["body"],
        Head_Direction=values["head_direction"],
        Eyes_Direction=values["eyes_direction"],
        Background=values["background"],
        Mouth_Emotion=values["mouth_emotion"],
        Mouth_Name=values["mouth_name"],
        zoom=values["zoom"],
        blink=values["blink"],
    )
    return image


def _render_with_fallback(counter: int, row: Dict[str, Any]):
    values = _values_from_row(row)
    try:
        return _render(values)
    except (FileNotFoundError, KeyError, IndexError, ValueError, TypeError) as exc:
        # Retry with the safe defaults so one missing asset does not stop the whole video.
        # The warning names the missing asset so it can be fixed properly later.
        print(f"[FRAME_GEN][WARN] Frame {counter}: asset missing ({exc}); using defaults.")
        fallback = dict(values)
        fallback.update(
            {
                "emotion": SAFE_DEFAULTS["Emotion"],
                "eyes_direction": SAFE_DEFAULTS["Eyes_Direction"],
                "body": SAFE_DEFAULTS["Body"],
                "background": SAFE_DEFAULTS["Background"],
                "mouth_emotion": SAFE_DEFAULTS["Mouth_Emotion"],
                "mouth_name": SAFE_DEFAULTS["Mouth_Name"],
            }
        )
        try:
            return _render(fallback)
        except Exception as exc2:
            raise RuntimeError(
                f"Frame {counter}: could not render even with defaults. Row: {row}. Error: {exc2}"
            ) from exc2


def save_frames_from_csv(csv_file: str) -> None:
    target_csv = _ensure_csv_exists(csv_file)

    with open(target_csv, newline="", encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile)
        counter = 0

        for row in reader:
            values = _values_from_row(row)
            key = (
                values["character"]
                + values["emotion"]
                + values["body"]
                + values["head_direction"]
                + values["eyes_direction"]
                + values["background"]
                + values["mouth_emotion"]
                + values["mouth_name"]
                + str(values["zoom"])
                + str(values["blink"])
            )
            image_file = os.path.join(mypath, f"{key}.png")

            if key not in frame_data["key_counter"]:
                frame_data["key_counter"][key] = 1

                if os.path.exists(image_file):
                    print(f"Frame {counter} - Image {image_file} already exists, using existing image")
                else:
                    image = _render_with_fallback(counter, row)
                    image.save(image_file)
                    print(f"Frame {counter} saved as {image_file}")
            else:
                frame_data["key_counter"][key] = frame_data["key_counter"][key] + 1

            frame_data["frame_key"][counter] = key
            counter += 1

    if counter == 0:
        raise RuntimeError(f"'{target_csv}' has no frame rows; nothing to render.")

    print(f"[FRAME_GEN] Rendered {counter} frame rows.")
    with open("frameCreationInfo.json", "w", encoding="utf-8") as outfile:
        json.dump(frame_data, outfile)


def main() -> None:
    """Main function to run frame generation."""
    save_frames_from_csv("video_frames_info.csv")


if __name__ == "__main__":
    main()
