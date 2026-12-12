import argparse
import json
import os
import traceback

from brain_requests.speach_aligner import TranscriptionService
from brain_requests.text_aligner import TextAnalyzer
from brain_requests.utils import update_values
from utils.add_phonemes import add_phonemes
from utils.constants import emotions, body_actions, screen_mode, characters
from utils.update_character_asset_name import update_assets
from utils.frame_info_generator import video_frames_info


def parse_args():
    parser = argparse.ArgumentParser(description="Analyze script+audio into frame instructions.")
    parser.add_argument("--script", required=True, help="Path to the story text file.")
    parser.add_argument(
        "--audio",
        help="Path to an existing audio file. If omitted, audio is synthesized via ElevenLabs.",
    )
    parser.add_argument("--out-dir", help="Output directory (default: ./build/<name>).")
    parser.add_argument("--fps", type=int, default=24, help="Frames per second (default 24).")
    return parser.parse_args()


def get_alignment(script_text, audio_path, out_dir):
    """Return a Gentle-shaped {"transcript","words"} dict."""
    if audio_path:
        script_path = os.path.join(out_dir, "script.txt")
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(script_text)
        files = [
            ("transcript", script_path, "text/plain"),
            ("audio", audio_path, "application/octet-stream"),
        ]
        service = TranscriptionService(files=files)
        return service.send_request()

    voice_path = os.path.join(out_dir, "voice.mp3")
    alignment_path = os.path.splitext(voice_path)[0] + ".alignment.json"

    if os.path.exists(alignment_path) and os.path.exists(voice_path):
        print(f"Reusing existing synthesis: {voice_path}")
        with open(alignment_path, encoding="utf-8") as f:
            return json.load(f)

    from brain_requests import tts

    return tts.synthesize(script_text, voice_path)


def _clamp_segments_to_duration(segments, max_end):
    """Ensure LLM time segments do not exceed audio/word end time when present."""
    if not isinstance(segments, list) or max_end is None or max_end <= 0:
        return segments

    cleaned = []
    for item in segments:
        if not isinstance(item, dict):
            continue
        row = dict(item)
        span = row.get("text")
        if isinstance(span, dict):
            s = span.get("start")
            e = span.get("end")
            if isinstance(s, (int, float)) and isinstance(e, (int, float)):
                if s >= max_end:
                    continue
                new_span = dict(span)
                new_span["end"] = min(float(e), float(max_end))
                if new_span["end"] < new_span["start"]:
                    new_span["end"] = new_span["start"]
                row["text"] = new_span
        cleaned.append(row)
    return cleaned if cleaned else segments


def _get_max_word_end(response_json):
    words = response_json.get("words") if isinstance(response_json, dict) else None
    if not isinstance(words, list) or not words:
        return None
    ends = [w.get("end") for w in words if isinstance(w, dict) and isinstance(w.get("end"), (int, float))]
    return max(ends) if ends else None


def main():
    args = parse_args()

    with open(args.script, encoding="utf-8") as f:
        script_text = f.read()

    name = os.path.splitext(os.path.basename(args.script))[0]
    out_dir = args.out_dir or os.path.join("build", name)
    os.makedirs(out_dir, exist_ok=True)

    analyzer = TextAnalyzer()

    response_json = get_alignment(script_text, args.audio, out_dir)
    transcript = response_json["transcript"]
    max_end = _get_max_word_end(response_json)

    eyes_movement = _clamp_segments_to_duration(analyzer.get_eyes_movement_instructions(transcript), max_end)
    character = _clamp_segments_to_duration(analyzer.get_character(transcript, characters), max_end)
    emotions_result = _clamp_segments_to_duration(analyzer.get_emotion(transcript, emotions), max_end)
    body_action = _clamp_segments_to_duration(analyzer.get_body_action(transcript, body_actions), max_end)
    intensity = _clamp_segments_to_duration(analyzer.get_intensity(transcript), max_end)
    zoom = _clamp_segments_to_duration(analyzer.get_zoom(transcript), max_end)
    screen_mode_result = _clamp_segments_to_duration(analyzer.get_screen_mode(transcript, screen_mode), max_end)

    update_values(response_json, eyes_movement, "eyes_direction", "M")
    for word in response_json.get("words", []):
        eyes = word.get("eyes_direction")
        word["head_direction"] = eyes.split("_")[-1] if isinstance(eyes, str) and eyes else "M"
    update_values(response_json, character, "character", 1)
    update_values(response_json, emotions_result, "emotion", 1)
    update_values(response_json, body_action, "body_action", 3)
    update_values(response_json, intensity, "intensity", 1)
    update_values(response_json, zoom, "zoom", 0)
    update_values(response_json, screen_mode_result, "screen_mode", 1)

    print("[CORE] Running add_phonemes...")
    add_phonemes(response_json, FRAME_PER_SECOUND=args.fps)

    print("[CORE] Running update_assets...")
    update_assets(response_json)

    print("[CORE] Running video_frames_info...")
    video_frames_info(response_json)

    out_path = os.path.join(out_dir, "output_test.json")
    with open(out_path, "w", encoding="utf-8") as json_file:
        json.dump(response_json, json_file, indent=4, ensure_ascii=False)

    print(f"Wrote {out_path}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        raise
