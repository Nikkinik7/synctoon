import json
import os
import re
from typing import Any, Dict, List, Optional
import requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


def get_api_keys() -> List[str]:
    keys: List[str] = []
    bulk = os.environ.get("GEMINI_API_KEYS", "")
    for part in bulk.replace("\n", ",").split(","):
        k = part.strip()
        if k and k not in keys:
            keys.append(k)
    for name in [
        "GEMINI_API_KEY_1",
        "GEMINI_API_KEY_2",
        "GEMINI_API_KEY_3",
        "GEMINI_API_KEY_4",
        "GEMINI_API_KEY_5",
    ]:
        k = os.environ.get(name, "").strip()
        if k and k not in keys:
            keys.append(k)
    return keys


def generate_seo_metadata(keys: List[str], context_text: str) -> Dict[str, Any]:
    prompt = (
        "Generate YouTube SEO metadata for a video based on this topic/script/caption:\n"
        f"{context_text}\n\n"
        "Include trending keywords and relevant hashtags in the description.\n"
        "Return ONLY valid JSON with keys:\n"
        '{"title": "catchy SEO title under 95 chars", '
        '"description": "engaging description with trending keywords and hashtags", '
        '"tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"]}'
    )
    models = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for key in keys:
            try:
                resp = requests.post(
                    f"{url}?key={key}",
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                    timeout=60,
                )
                if resp.status_code == 200:
                    raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                    match = re.search(r"\{.*\}", raw, re.DOTALL)
                    if match:
                        parsed = json.loads(match.group(0))
                        if isinstance(parsed, dict) and parsed.get("title"):
                            return parsed
            except Exception:
                continue

    fallback_title = (context_text[:85] or "Animated Story Video").strip()
    return {
        "title": fallback_title,
        "description": f"{context_text}\n\n#shorts #story #animation #trending #viral",
        "tags": ["shorts", "story", "animation", "trending", "viral", "malayalam"],
    }


def download_video_if_needed(out_mp4: str) -> str:
    if os.path.isfile(out_mp4) and os.path.getsize(out_mp4) > 0:
        return out_mp4

    video_url = os.environ.get("INPUT_VIDEO_URL", "").strip()
    file_id = ""

    payload_raw = os.environ.get("EVENT_PAYLOAD", "")
    if payload_raw and payload_raw != "null":
        payload = json.loads(payload_raw)
        video_url = str(payload.get("video_url") or payload.get("url") or video_url).strip()
        file_id = str(payload.get("file_id") or payload.get("document_file_id") or "").strip()

    if video_url:
        r = requests.get(video_url, stream=True, timeout=120)
        r.raise_for_status()
        with open(out_mp4, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
        return out_mp4

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if bot_token and file_id:
        info = requests.get(
            f"https://api.telegram.org/bot{bot_token}/getFile",
            params={"file_id": file_id},
            timeout=30,
        ).json()
        tg_path = info.get("result", {}).get("file_path")
        if tg_path:
            dl_url = f"https://api.telegram.org/file/bot{bot_token}/{tg_path}"
            r = requests.get(dl_url, stream=True, timeout=120)
            r.raise_for_status()
            with open(out_mp4, "wb") as f:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            return out_mp4

    raise RuntimeError("No video_url, local video.mp4, or Telegram file_id provided for YouTube upload.")


def upload_to_youtube(video_path: str, seo: Dict[str, Any]) -> str:
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    youtube = build("youtube", "v3", credentials=creds)

    tags = seo.get("tags") if isinstance(seo.get("tags"), list) else []
    clean_tags = [str(t).lstrip("#").strip() for t in tags if str(t).strip()][:15]
    privacy = os.environ.get("YOUTUBE_PRIVACY_STATUS", "public").strip() or "public"

    body = {
        "snippet": {
            "title": str(seo.get("title", "Video"))[:100],
            "description": str(seo.get("description", ""))[:4900],
            "tags": clean_tags,
            "categoryId": "24",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response: Optional[Dict[str, Any]] = None
    while response is None:
        _, response = request.next_chunk()

    vid_id = response.get("id", "")
    return f"https://youtube.com/watch?v={vid_id}" if vid_id else ""


def main() -> None:
    keys = get_api_keys()
    if not keys:
        raise RuntimeError("No GEMINI_API_KEY configured.")

    os.makedirs("output", exist_ok=True)
    mp4_path = download_video_if_needed("output/video.mp4")

    context_text = os.environ.get("INPUT_TEXT", "").strip()
    payload_raw = os.environ.get("EVENT_PAYLOAD", "")
    if not context_text and payload_raw and payload_raw != "null":
        payload = json.loads(payload_raw)
        context_text = str(
            payload.get("caption") or payload.get("text") or payload.get("title") or ""
        ).strip()

    if not context_text and os.path.isfile("output/script.txt"):
        with open("output/script.txt", "r", encoding="utf-8") as f:
            context_text = f.read().strip()

    seo = generate_seo_metadata(keys, context_text or "Animated story video")
    yt_url = upload_to_youtube(mp4_path, seo)

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if bot_token and chat_id:
        msg = f"✅ Uploaded to YouTube!\nTitle: {seo.get('title')}\nLink: {yt_url}"
        requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            data={"chat_id": chat_id, "text": msg[:4000]},
            timeout=30,
        )
    print(f"Uploaded: {yt_url}")


if __name__ == "__main__":
    main()
