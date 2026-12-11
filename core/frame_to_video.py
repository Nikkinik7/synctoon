import argparse
import json
import os
import shutil
import subprocess
from datetime import datetime

import cv2


def upload_to_youtube(video_path: str, title: str, description: str = ""):
    """Upload video to YouTube Data API v3 if OAuth credentials exist in env."""
    client_id = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()

    if not (client_id and client_secret and refresh_token):
        print("[YouTube] OAuth secrets not set; skipping YouTube upload.")
        return

    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        creds = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=client_id,
            client_secret=client_secret,
            scopes=["https://www.googleapis.com/auth/youtube.upload"],
        )
        youtube = build("youtube", "v3", credentials=creds)
        privacy = os.environ.get("YOUTUBE_PRIVACY_STATUS", "unlisted").strip() or "unlisted"

        body = {
            "snippet": {
                "title": title[:100],
                "description": description[:5000],
                "categoryId": "22",
            },
            "status": {
                "privacyStatus": privacy,
                "selfDeclaredMadeForKids": False,
            },
        }
        media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        response = None
        while response is None:
            _status, response = request.next_chunk()
        print(f"[YouTube] Uploaded successfully! Video ID: {response.get('id')}")
    except Exception as exc:
        print(f"[YouTube] Upload failed: {exc}")


def mux_audio_and_h264(raw_video_path: str, audio_path: str | None, final_video_path: str):
    """Merge audio track using ffmpeg and encode H.264 MP4."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        shutil.move(raw_video_path, final_video_path)
        print("[FFmpeg] ffmpeg not installed; saved silent/raw video.")
        return

    cmd = [ffmpeg_bin, "-y", "-i", raw_video_path]
    has_audio = bool(audio_path and os.path.exists(audio_path))
    if has_audio:
        cmd += ["-i", audio_path]

    cmd += [
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "fast",
        "-crf",
        "23",
    ]
    if has_audio:
        cmd += ["-c:a", "aac", "-b:a", "128k", "-shortest"]

    cmd.append(final_video_path)
    subprocess.run(cmd, check=True)
    if os.path.exists(raw_video_path) and raw_video_path != final_video_path:
        os.remove(raw_video_path)


def convert_frames_to_video(path_in: str, path_out: str, fps: float, audio_path: str | None = None):
    with open("./frameCreationInfo.json", "r", encoding="utf-8") as f:
        frame_data = json.load(f)

    frame_map = frame_data.get("frame_key", {})
    total_frames = len(frame_map)
    if total_frames == 0:
        raise RuntimeError("No frames found in frameCreationInfo.json")

    first_key = frame_map.get("0") or frame_map.get(0)
    first_frame_path = os.path.join(path_in, f"{first_key}.png")
    img = cv2.imread(first_frame_path)
    if img is None:
        raise RuntimeError(f"Unable to read first frame: {first_frame_path}")

    height, width, _ = img.shape
    os.makedirs(os.path.dirname(os.path.abspath(path_out)), exist_ok=True)
    raw_path = path_out + ".raw.mp4"

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    out = cv2.VideoWriter(raw_path, fourcc, fps, (width, height))
    if not out.isOpened():
        raise RuntimeError("OpenCV VideoWriter could not be opened")

    print(f"Creating video with {total_frames} frames...")
    for idx in range(total_frames):
        key = frame_map.get(str(idx)) or frame_map.get(idx)
        if not key:
            continue
        filename = os.path.join(path_in, f"{key}.png")
        frame_img = cv2.imread(filename)
        if frame_img is None:
            continue
        if (frame_img.shape[1], frame_img.shape[0]) != (width, height):
            frame_img = cv2.resize(frame_img, (width, height))
        out.write(frame_img)

    out.release()
    mux_audio_and_h264(raw_path, audio_path, path_out)
    print(f"Final video saved to {path_out}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-n", "--name", help="Name of output video (without .mp4)")
    parser.add_argument("--audio", help="Path to narration audio file (e.g. voice.mp3)")
    parser.add_argument("--fps", type=float, default=24.0, help="Frames per second")
    args = parser.parse_args()

    os.makedirs("./videos", exist_ok=True)
    video_title = args.name or datetime.now().strftime("story_%Y%m%d_%H%M%S")
    path_out = f"./videos/{video_title}.mp4"

    audio_candidate = args.audio or "./build/voice.mp3"
    if not os.path.exists(audio_candidate):
        # Also check first voice.mp3 inside ./build
        if os.path.isdir("./build"):
            for root, _dirs, files in os.walk("./build"):
                if "voice.mp3" in files:
                    audio_candidate = os.path.join(root, "voice.mp3")
                    break

    convert_frames_to_video("./video_frames/", path_out, args.fps, audio_candidate)
    upload_to_youtube(path_out, title=video_title, description=f"Automated narration video: {video_title}")


if __name__ == "__main__":
    main()
