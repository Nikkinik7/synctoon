import json
import os
import re
import time
from typing import Any, Dict, List, Optional
import requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


def get_api_keys() -> List[str]:
    keys: List[str] = []
    for name in [
        "GEMINI_API_KEYS",
        "GEMINI_API_KEY",
        "GEMINI_API_KEY_1",
        "GEMINI_API_KEY_2",
        "GEMINI_API_KEY_3",
        "GEMINI_API_KEY_4",
        "GEMINI_API_KEY_5",
    ]:
        raw = os.environ.get(name, "")
        for part in raw.replace("\n", ",").split(","):
            k = part.strip()
            if k and k not in keys:
                keys.append(k)
    return keys


def upload_video_to_gemini(video_path: str, api_key: str) -> Optional[Dict[str, str]]:
    """Uploads the MP4 to Gemini File API and waits until it is ACTIVE so Gemini can watch/listen to it."""
    if not os.path.isfile(video_path):
        return None
    file_size = os.path.getsize(video_path)
    if file_size == 0 or file_size > 200 * 1024 * 1024:
        return None

    start_url = f"https://generativelanguage.googleapis.com/upload/v1beta/files?key={api_key}"
    headers = {
        "X-Goog-Upload-Protocol": "resumable",
        "X-Goog-Upload-Command": "start",
        "X-Goog-Upload-Header-Content-Length": str(file_size),
        "X-Goog-Upload-Header-Content-Type": "video/mp4",
        "Content-Type": "application/json",
    }
    init_resp = requests.post(
        start_url,
        headers=headers,
        json={"file": {"display_name": os.path.basename(video_path)}},
        timeout=30,
    )
    if init_resp.status_code != 200:
        return None

    upload_url = init_resp.headers.get("X-Goog-Upload-URL")
    if not upload_url:
        return None

    with open(video_path, "rb") as f:
        video_bytes = f.read()

    fin_resp = requests.post(
        upload_url,
        headers={
            "Content-Length": str(file_size),
            "X-Goog-Upload-Offset": "0",
            "X-Goog-Upload-Command": "upload, finalize",
        },
        data=video_bytes,
        timeout=180,
    )
    if fin_resp.status_code != 200:
        return None

    file_info = fin_resp.json().get("file", {})
    file_uri = file_info.get("uri")
    file_name = file_info.get("name")
    if not file_uri or not file_name:
        return None

    for _ in range(20):
        state = file_info.get("state")
        if state == "ACTIVE":
            return {"uri": file_uri, "name": file_name}
        if state == "FAILED":
            return None
        time.sleep(2)
        poll = requests.get(
            f"https://generativelanguage.googleapis.com/v1beta/{file_name}?key={api_key}",
            timeout=15,
        )
        if poll.status_code == 200:
            file_info = poll.json()

    return None


def delete_gemini_file(file_name: str, api_key: str) -> None:
    try:
        requests.delete(
            f"https://generativelanguage.googleapis.com/v1beta/{file_name}?key={api_key}",
            timeout=15,
        )
    except Exception:
        pass


def generate_seo_metadata(
    keys: List[str], context_text: str, video_path: str = ""
) -> Dict[str, Any]:
    has_text = bool(context_text.strip())

    if has_text:
        prompt = (
            "Generate viral YouTube Shorts SEO metadata in Malayalam based on this topic/script/caption:\n"
            f"{context_text}\n\n"
            "Rules:\n"
            "1. Title MUST be catchy, emotional/curiosity-driven in Malayalam script (under 90 characters).\n"
            "2. Description MUST be in Malayalam with trending Malayalam & English hashtags (#MalayalamShorts #Nostalgia #Kerala etc.).\n"
            "3. Tags should mix Malayalam script and Manglish/English search keywords.\n"
            "Return ONLY valid JSON with keys:\n"
            '{"title": "Malayalam SEO title under 90 chars", '
            '"description": "Malayalam description with trending keywords and hashtags", '
            '"tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"]}'
        )
    else:
        prompt = (
            "Watch and listen carefully to the attached video to understand its exact story, narration, and topic.\n"
            "Then generate viral YouTube Shorts SEO metadata in Malayalam for this video.\n\n"
            "Rules:\n"
            "1. Title MUST be catchy and in Malayalam script reflecting what happens/is spoken in the video (under 90 characters).\n"
            "2. Description MUST summarize the video in Malayalam and include trending Malayalam & English hashtags (#MalayalamShorts #Kerala etc.).\n"
            "3. Tags should mix Malayalam script and Manglish/English search keywords relevant to the video's actual content.\n"
            "Return ONLY valid JSON with keys:\n"
            '{"title": "Malayalam SEO title under 90 chars", '
            '"description": "Malayalam description with trending keywords and hashtags", '
            '"tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"]}'
        )

    models = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]

    for key in keys:
        uploaded_file: Optional[Dict[str, str]] = None
        if not has_text and video_path:
            print("No caption found. Uploading video to Gemini to detect topic...")
            uploaded_file = upload_video_to_gemini(video_path, key)

        parts: List[Dict[str, Any]] = []
        if uploaded_file:
            parts.append({"file_data": {"mime_type": "video/mp4", "file_uri": uploaded_file["uri"]}})
        parts.append({"text": prompt})

        try:
            for model in models:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                try:
                    resp = requests.post(
                        f"{url}?key={key}",
                        json={"contents": [{"parts": parts}]},
                        timeout=120,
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
        finally:
            if uploaded_file:
                delete_gemini_file(uploaded_file["name"], key)

        if not has_text and uploaded_file is None:
            break

    fallback_title = (context_text[:85] or "മലയാളം ഷോർട്ട് വീഡിയോ | Malayalam Shorts").strip()
    return {
        "title": fallback_title,
        "description": f"{context_text}\n\n#MalayalamShorts #Kerala #Trending #Viral #Shorts",
        "tags": ["malayalam shorts", "kerala", "malayalam story", "trending", "viral", "shorts"],
    }


def normalize_gdrive_url(url: str) -> str:
    match = re.search(r"drive\.google\.com/(?:file/d/|open\?id=|uc\?id=)([a-zA-Z0-9_-]+)", url)
    if match:
        file_id = match.group(1)
        return f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
    return url


def download_from_google_drive(url: str, out_mp4: str) -> None:
    session = requests.Session()
    direct_url = normalize_gdrive_url(url)
    resp = session.get(direct_url, stream=True, timeout=180)
    resp.raise_for_status()

    # Check if Google Drive returned an HTML virus-scan warning page for larger files
    content_type = resp.headers.get("Content-Type", "")
    if "text/html" in content_type:
        html_text = resp.text
        confirm_match = re.search(r'name="confirm"\s+value="([^"]+)"', html_text)
        uuid_match = re.search(r'name="uuid"\s+value="([^"]+)"', html_text)
        id_match = re.search(r'name="id"\s+value="([^"]+)"', html_text)
        if id_match:
            params: Dict[str, str] = {
                "id": id_match.group(1),
                "export": "download",
                "confirm": confirm_match.group(1) if confirm_match else "t",
            }
            if uuid_match:
                params["uuid"] = uuid_match.group(1)
            resp = session.get(
                "https://drive.usercontent.google.com/download",
                params=params,
                stream=True,
                timeout=180,
            )
            resp.raise_for_status()

    with open(out_mp4, "wb") as f:
        for chunk in resp.iter_content(chunk_size=65536):
            if chunk:
                f.write(chunk)

    if os.path.getsize(out_mp4) < 5000:
        raise RuntimeError("Downloaded file is too small or Google Drive link is not publicly accessible ('Anyone with the link').")


def download_video_if_needed(out_mp4: str) -> str:
    if os.path.isfile(out_mp4) and os.path.getsize(out_mp4) > 0:
        return out_mp4

    raw_video = os.environ.get("INPUT_VIDEO_URL", "").strip()
    file_id = os.environ.get("INPUT_FILE_ID", "").strip()

    payload_raw = os.environ.get("EVENT_PAYLOAD", "")
    if payload_raw and payload_raw != "null":
        payload = json.loads(payload_raw)
        raw_video = str(payload.get("video_url") or payload.get("url") or raw_video).strip()
        file_id = str(payload.get("file_id") or payload.get("document_file_id") or file_id).strip()

    video_url = ""
    if raw_video.startswith(("http://", "https://")):
        video_url = raw_video
    elif raw_video and not file_id:
        file_id = raw_video

    if video_url:
        if "drive.google.com" in video_url or "drive.usercontent.google.com" in video_url:
            download_from_google_drive(video_url, out_mp4)
        else:
            r = requests.get(video_url, stream=True, timeout=180)
            r.raise_for_status()
            with open(out_mp4, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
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
        if not info.get("ok"):
            raise RuntimeError(f"Telegram getFile failed (file may exceed 20MB limit): {info}")
        tg_path = info.get("result", {}).get("file_path")
        if tg_path:
            dl_url = f"https://api.telegram.org/file/bot{bot_token}/{tg_path}"
            r = requests.get(dl_url, stream=True, timeout=120)
            r.raise_for_status()
            with open(out_mp4, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
            return out_mp4

    raise RuntimeError("No valid video_url or Telegram file_id provided for YouTube upload.")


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

    seo = generate_seo_metadata(keys, context_text, video_path=mp4_path)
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
