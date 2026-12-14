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


def send_tg_notice(text: str) -> None:
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if bot_token and chat_id:
        try:
            requests.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                data={"chat_id": chat_id, "text": text[:4000]},
                timeout=30,
            )
        except Exception:
            pass


def parse_structured_post_copy(raw_caption: str) -> Dict[str, Any]:
    text = raw_caption.strip()
    if not text:
        return {}

    yt_title = ""
    yt_desc = ""
    yt_tags: List[str] = []

    title_match = re.search(
        r"YouTube\s+Shorts\s+title\s*\n+(.+?)(?=\n+YouTube\s+description|\Z)",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if title_match:
        yt_title = title_match.group(1).strip().splitlines()[0].strip()

    desc_match = re.search(
        r"YouTube\s+description\s*\n+(.+?)(?=\n+Tags\b|\n+Facebook\s+Reel\s+caption|\n+Pinned\s+comment|\Z)",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if desc_match:
        yt_desc = desc_match.group(1).strip()

    tags_match = re.search(
        r"Tags(?:\s*\(\d+\))?\s*\n+(.+?)(?=\n+Facebook\s+Reel\s+caption|\n+Pinned\s+comment|\Z)",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if tags_match:
        raw_tags = tags_match.group(1).strip()
        yt_tags = [t.lstrip("#").strip() for t in raw_tags.split(",") if t.strip()]

    if yt_title or yt_desc or yt_tags:
        return {
            "is_structured": True,
            "title": yt_title,
            "description": yt_desc,
            "tags": yt_tags,
        }

    return {"is_structured": False, "raw": text}


def upload_video_to_gemini(video_path: str, api_key: str) -> Optional[Dict[str, str]]:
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

    res_json = fin_resp.json()
    file_info = res_json.get("file", res_json)
    file_uri = file_info.get("uri")
    file_name = file_info.get("name")
    if not file_uri or not file_name:
        return None

    for _ in range(25):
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
            p_json = poll.json()
            file_info = p_json.get("file", p_json)

    return None


def delete_gemini_file(file_name: str, api_key: str) -> None:
    try:
        requests.delete(
            f"https://generativelanguage.googleapis.com/v1beta/{file_name}?key={api_key}",
            timeout=15,
        )
    except Exception:
        pass


def compare_or_generate_seo(
    keys: List[str], user_caption: str, video_path: str = ""
) -> Dict[str, Any]:
    parsed_copy = parse_structured_post_copy(user_caption)
    has_draft = bool(user_caption.strip())

    if parsed_copy.get("is_structured"):
        draft_summary = (
            f"Title: {parsed_copy.get('title', '')}\n"
            f"Description:\n{parsed_copy.get('description', '')}\n"
            f"Tags: {', '.join(parsed_copy.get('tags', []))}"
        )
        prompt = (
            "Watch and listen carefully to the attached video.\n"
            "The creator provided structured YouTube Shorts metadata:\n"
            f"---\n{draft_summary}\n---\n\n"
            "TASK:\n"
            "1. Compare this Title, Description, and Tags against the actual video content.\n"
            "2. If they accurately match the video and are high-quality, KEEP them intact (decision: 'kept').\n"
            "3. Only if there is a factual mismatch with the video or missing key Malayalam/English tags, MODIFY and refine them (decision: 'modified').\n"
            "Return ONLY valid JSON with keys:\n"
            '{"decision": "kept or modified", '
            '"reason": "short Malayalam note explaining why kept or modified", '
            '"title": "Final YouTube title under 95 chars", '
            '"description": "Final YouTube description with hashtags", '
            '"tags": ["tag1", "tag2", ...]}'
        )
    elif has_draft:
        prompt = (
            "Watch and listen carefully to the attached video.\n"
            "The creator provided this caption/SEO note:\n"
            f"---\n{user_caption}\n---\n\n"
            "TASK:\n"
            "1. Compare the creator's caption against what actually happens and is spoken in the video.\n"
            "2. If it is already a strong, complete YouTube title/description matching the video, KEEP it (decision: 'kept'); otherwise expand/optimize it into a viral Malayalam YouTube Shorts title, description with hashtags, and 15 tags (decision: 'modified').\n"
            "Return ONLY valid JSON with keys:\n"
            '{"decision": "kept or modified", '
            '"reason": "short Malayalam note explaining why kept or modified", '
            '"title": "Final Malayalam SEO title under 95 chars", '
            '"description": "Final Malayalam description with hashtags", '
            '"tags": ["tag1", "tag2", ...]}'
        )
    else:
        prompt = (
            "Watch and listen carefully to the attached video to understand the full Malayalam story, narration, characters, and emotion.\n"
            "Generate viral YouTube Shorts SEO metadata in Malayalam based on the actual video content.\n\n"
            "STRICT RULES:\n"
            "1. Title MUST be catchy, emotional/curiosity-driven in Malayalam script reflecting the exact story in the video (under 90 characters). NEVER output generic English words like 'Story'.\n"
            "2. Description MUST summarize the video's story in natural Malayalam and include trending Malayalam & English hashtags (#MalayalamShorts #Kerala #Nostalgia etc.).\n"
            "3. Tags should mix Malayalam script and Manglish/English search keywords relevant to the video.\n"
            "Return ONLY valid JSON with keys:\n"
            '{"decision": "auto_generated", '
            '"reason": "വീഡിയോയിലെ കഥ അനലൈസ് ചെയ്ത് തയ്യാറാക്കിയത്", '
            '"title": "Malayalam SEO title under 90 chars", '
            '"description": "Malayalam description with trending keywords and hashtags", '
            '"tags": ["tag1", "tag2", "tag3", "tag4", "tag5", "tag6", "tag7", "tag8"]}'
        )

    models = ["gemini-2.5-flash", "gemini-3.5-flash-lite"]

    for key in keys:
        uploaded_file: Optional[Dict[str, str]] = None
        if video_path:
            print("Uploading video to Gemini to analyze audio & visuals...")
            uploaded_file = upload_video_to_gemini(video_path, key)

        if video_path and uploaded_file is None:
            continue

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

    if parsed_copy.get("is_structured"):
        return {
            "decision": "kept_direct",
            "reason": "നൽകിയ YouTube SEO ഫോർമാറ്റ് നേരിട്ട് ഉപയോഗിച്ചു",
            "title": parsed_copy.get("title") or "മലയാളം ഷോർട്ട് വീഡിയോ | Malayalam Shorts",
            "description": parsed_copy.get("description") or "",
            "tags": parsed_copy.get("tags") or ["malayalam shorts", "kerala"],
        }

    first_line = user_caption.splitlines()[0].strip() if has_draft else ""
    fallback_title = (first_line[:85] or "ഹൃദയസ്പർശിയായ മലയാളം കഥ | Malayalam Shorts").strip()
    return {
        "decision": "fallback",
        "reason": "Fallback metadata used",
        "title": fallback_title,
        "description": f"{user_caption}\n\n#MalayalamShorts #Kerala #MalayalamStory #Viral #Shorts".strip(),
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
        raise RuntimeError(
            "Google Drive download returned an HTML page instead of MP4. "
            "Make sure the Drive file sharing is set to 'Anyone with the link' (Viewer)."
        )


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


def upload_to_youtube(video_path: str, seo: Dict[str, Any], thumb_path: str = "") -> str:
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
    clean_tags = [str(t).lstrip("#").strip() for t in tags if str(t).strip()][:20]
    privacy = os.environ.get("YOUTUBE_PRIVACY_STATUS", "public").strip() or "public"

    body = {
        "snippet": {
            "title": str(seo.get("title", "മലയാളം ഷോർട്ട് വീഡിയോ"))[:100],
            "description": str(seo.get("description", ""))[:4900],
            "tags": clean_tags,
            "categoryId": "24",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": True,
        },
    }

    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response: Optional[Dict[str, Any]] = None
    while response is None:
        _, response = request.next_chunk()

    vid_id = response.get("id", "")
    if vid_id and thumb_path and os.path.isfile(thumb_path):
        try:
            youtube.thumbnails().set(
                videoId=vid_id,
                media_body=MediaFileUpload(thumb_path, mimetype="image/jpeg"),
            ).execute()
            print("Custom thumbnail uploaded successfully.")
        except Exception as e:
            print("Thumbnail upload skipped/failed:", e)

    return f"https://youtube.com/watch?v={vid_id}" if vid_id else ""


def main() -> None:
    try:
        keys = get_api_keys()
        if not keys:
            raise RuntimeError("No GEMINI_API_KEY configured.")

        os.makedirs("output", exist_ok=True)
        mp4_path = download_video_if_needed("output/video.mp4")

        user_seo = os.environ.get("CAPTION", "").strip() or os.environ.get("INPUT_TEXT", "").strip()
        thumb_path = os.environ.get("THUMBNAIL_PATH", "").strip()

        payload_raw = os.environ.get("EVENT_PAYLOAD", "")
        if payload_raw and payload_raw != "null":
            payload = json.loads(payload_raw)
            if not user_seo:
                user_seo = str(payload.get("caption") or payload.get("text") or "").strip()
            if not thumb_path:
                thumb_path = str(payload.get("thumbnail_path") or "").strip()

        seo = compare_or_generate_seo(keys, user_seo, video_path=mp4_path)
        yt_url = upload_to_youtube(mp4_path, seo, thumb_path=thumb_path)

        thumb_note = "\n🖼️ Custom Thumbnail: Set" if (thumb_path and os.path.isfile(thumb_path)) else ""
        reason_note = f"\nℹ️ SEO ({seo.get('decision', '')}): {seo.get('reason', '')}" if seo.get("reason") else ""
        msg = (
            f"✅ Uploaded to YouTube!\n"
            f"Title: {seo.get('title')}\n"
            f"🤖 Altered/Synthetic AI Content: Yes"
            f"{thumb_note}{reason_note}\n"
            f"Link: {yt_url}"
        )
        send_tg_notice(msg)
        print(f"Uploaded: {yt_url}")

    except Exception as exc:
        err_msg = f"❌ YouTube upload failed:\n{exc}"
        print(err_msg)
        send_tg_notice(err_msg)
        raise


if __name__ == "__main__":
    main()
