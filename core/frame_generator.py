import csv
import glob
import json
import os
from typing import Any, Dict, List, Optional

import numpy as np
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
    rows: List[Dict[str, Any]] = []
    if not isinstance(data, dict):
        return rows

    raw_frames = data.get("frames")
    if isinstance(raw_frames, list) and raw_frames:
        for idx, fr in enumerate(raw_frames):
            if not isinstance(fr, dict):
                continue
            char_val = fr.get("character_name") or fr.get("character") or "character_1"
            emo_val = fr.get("emotion", 1)
            body_val = fr.get("body_action", 3)
            head_val = fr.get("head_direction", "M")
            eyes_val = fr.get("eyes_direction", "M")
            bg_val = fr.get("background") or fr.get("screen_mode") or "default"
            mouth_emo = fr.get("mouth_emotion") or emo_val
            mouth_name = fr.get("mouth_name") or "rest"
            zoom_val = _safe_int(fr.get("zoom"), 0)
            blink_val = _safe_bool(fr.get("blink"), False)

            rows.append(
                {
                    "Frame": fr.get("frame", idx),
                    "Character": str(char_val),
                    "Emotion": str(emo_val),
                    "Body": str(body_val),
                    "Head_Direction": str(head_val),
                    "Eyes_Direction": str(eyes_val),
                    "Background": str(bg_val),
                    "Mouth_Emotion": str(mouth_emo),
                    "Mouth_Name": str(mouth_name),
                    "Zoom": zoom_val,
                    "Blink": blink_val,
                }
            )
        return rows

    words = data.get("words")
    if isinstance(words, list) and words:
        for idx, w in enumerate(words):
            if not isinstance(w, dict):
                continue
            emo_val = w.get("emotion", 1)
            rows.append(
                {
                    "Frame": idx,
                    "Character": str(w.get("character_name") or w.get("character") or "character_1"),
                    "Emotion": str(emo_val),
                    "Body": str(w.get("body_action", 3)),
                    "Head_Direction": str(w.get("head_direction", "M")),
                    "Eyes_Direction": str(w.get("eyes_direction", "M")),
                    "Background": str(w.get("screen_mode", 1)),
                    "Mouth_Emotion": str(emo_val),
                    "Mouth_Name": "rest",
                    "Zoom": _safe_int(w.get("zoom"), 0),
                    "Blink": False,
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
    rows: List[Dict[str, Any]] = []
    if json_path:
        print(f"[FRAME_GEN] Generating '{csv_file}' from '{json_path}'...")
        with open(json_path, "r", encoding="utf-8") as f:
            rows = _build_rows_from_json(json.load(f))

    if not rows:
        rows = [
            {
                "Frame": 0,
                "Character": "character_1",
                "Emotion": "1",
                "Body": "3",
                "Head_Direction": "M",
                "Eyes_Direction": "M",
                "Background": "1",
                "Mouth_Emotion": "1",
                "Mouth_Name": "rest",
                "Zoom": 0,
                "Blink": False,
            }
        ]

    fieldnames = [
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
    out_dir = os.path.dirname(csv_file)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(csv_file, "w", newline="", encoding="utf-8") as out_csv:
        writer = csv.DictWriter(out_csv, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"[FRAME_GEN] Wrote '{csv_file}' ({len(rows)} rows).")
    return csv_file


def save_frames_from_csv(csv_file: str) -> None:
    target_csv = _ensure_csv_exists(csv_file)

    with open(target_csv, newline="", encoding="utf-8") as csvfile:
        reader = csv.DictReader(csvfile)
        counter = 0

        for row in reader:
            print(counter)

            character = str(row.get("Character") or "character_1")
            emotion = str(row.get("Emotion") or "1")
            body = str(row.get("Body") or "3")
            head_direction = str(row.get("Head_Direction") or "M")
            eyes_direction = str(row.get("Eyes_Direction") or "M")
            background = str(row.get("Background") or "default")
            mouth_emotion = str(row.get("Mouth_Emotion") or emotion)
            mouth_name = str(row.get("Mouth_Name") or "rest")
            zoom = _safe_int(row.get("Zoom"), 0)
            blink = _safe_bool(row.get("Blink"), False)

            key = (
                character
                + emotion
                + body
                + head_direction
                + eyes_direction
                + background
                + mouth_emotion
                + mouth_name
                + str(zoom)
                + str(blink)
            )
            image_file = os.path.join(mypath, f"{key}.png")

            if key not in frame_data["key_counter"]:
                frame_data["key_counter"][key] = 1

                if os.path.exists(image_file):
                    print(
                        f"Frame {counter} - Image {image_file} already exists, using existing image"
                    )
                else:
                    image, _metadata = manager.get_character(
                        Character=character,
                        Emotion=emotion,
                        Body=body,
                        Head_Direction=head_direction,
                        Eyes_Direction=eyes_direction,
                        Background=background,
                        Mouth_Emotion=mouth_emotion,
                        Mouth_Name=mouth_name,
                        zoom=zoom,
                        blink=blink,
                    )
                    image.save(image_file)
                    print(f"Frame {counter} saved as {image_file}")
            else:
                frame_data["key_counter"][key] = frame_data["key_counter"][key] + 1

            frame_data["frame_key"][counter] = key
            print(counter, " -- ", key)
            counter += 1

    with open("frameCreationInfo.json", "w", encoding="utf-8") as outfile:
        json.dump(frame_data, outfile)


def main() -> None:
    """Main function to run frame generation."""
    save_frames_from_csv("video_frames_info.csv")


if __name__ == "__main__":
    main()
