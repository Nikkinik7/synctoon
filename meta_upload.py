import os
import re
import sys
import time
import urllib.parse
import requests


def send_telegram_alert(text: str) -> None:
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        print("Telegram alert skipped: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing.")
        return
    try:
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        resp = requests.post(
            url,
            json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=20,
        )
        if not resp.ok:
            print(f"Telegram alert failed: {resp.status_code} {resp.text}")
    except Exception as exc:
        print(f"Telegram alert exception: {exc}")


def extract_gdrive_file_id(url: str) -> str | None:
    patterns = [
        r"/file/d/([a-zA-Z0-9_-]+)",
        r"[?&]id=([a-zA-Z0-9_-]+)",
        r"/d/([a-zA-Z0-9_-]+)",
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    return None


def download_video_from_source(source: str, output_path: str = "reel_video.mp4") -> str:
    source = source.strip()
    if os.path.isfile(source):
        return source

    if "drive.google.com" in source or "docs.google.com" in source:
        file_id = extract_gdrive_file_id(source)
        if not file_id:
            raise ValueError(f"Invalid Google Drive URL: {source}")

        session = requests.Session()
        download_url = f"https://drive.google.com/uc?export=download&id={file_id}"
        resp = session.get(download_url, stream=True, timeout=60)
        resp.raise_for_status()

        # Handle Google Drive virus scan confirmation token for larger files
        confirm_token = None
        for k, v in resp.cookies.items():
            if k.startswith("download_warning"):
                confirm_token = v
                break

        if not confirm_token:
            text_peek = resp.headers.get("Content-Type", "")
            if "text/html" in text_peek:
                html_content = resp.text
                m = re.search(r"confirm=([0-9A-Za-z_]+)", html_content)
                if m:
                    confirm_token = m.group(1)
                else:
                    m2 = re.search(r'name="uuid"\s+value="([^"]+)"', html_content)
                    if m2:
                        resp = session.get(
                            f"https://drive.google.com/uc?export=download&id={file_id}&confirm=t&uuid={m2.group(1)}",
                            stream=True,
                            timeout=120,
                        )
                        resp.raise_for_status()

        if confirm_token:
            resp = session.get(
                f"https://drive.google.com/uc?export=download&confirm={confirm_token}&id={file_id}",
                stream=True,
                timeout=120,
            )
            resp.raise_for_status()

        with open(output_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)

        if os.path.getsize(output_path) < 1024:
            with open(output_path, "r", errors="ignore") as f:
                snippet = f.read(300)
            raise RuntimeError(
                f"Google Drive file download failed (likely not shared as 'Anyone with the link'). Snippet: {snippet}"
            )

        return output_path

    # Direct HTTP/HTTPS video URL
    resp = requests.get(source, stream=True, timeout=120)
    resp.raise_for_status()
    with open(output_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=1024 * 256):
            if chunk:
                f.write(chunk)
    return output_path


def is_token_expired_error(payload: dict, status_code: int) -> bool:
    err = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(err, dict):
        return False
    code = err.get("code")
    subcode = err.get("error_subcode")
    msg = str(err.get("message", "")).lower()
    err_type = str(err.get("type", "")).lower()

    if code == 190:
        return True
    if subcode in (458, 459, 460, 463, 467):
        return True
    if any(
        phrase in msg
        for phrase in [
            "session has expired",
            "access token has expired",
            "error validating access token",
            "invalid oauth access token",
            "token has expired",
            "user has not authorized application",
        ]
    ):
        return True
    if status_code == 401 and "oauth" in err_type:
        return True
    return False


def handle_meta_response(platform_label: str, resp: requests.Response) -> dict:
    try:
        data = resp.json()
    except Exception:
        data = {"error": {"message": resp.text}}

    if resp.ok and "error" not in data:
        return data

    if is_token_expired_error(data, resp.status_code):
        err_msg = data.get("error", {}).get("message", "Token expired or invalid")
        alert = (
            f"⚠️ <b>{platform_label} ടോക്കൺ എക്സ്പയർ ആയി!</b>\n"
            f"കാരണങ്ങൾ: ടോക്കൺ കാലാവധി കഴിഞ്ഞതുകൊണ്ടോ (Expired) അസാധുവായതുകൊണ്ടോ ആണ് കണക്ട് ആവാത്തത്.\n"
            f"നടപടി: Graph API Explorer-ൽ നിന്ന് പുതിയ ടോക്കൺ എടുത്ത് GitHub Secrets അപ്‌ഡേറ്റ് ചെയ്യുക.\n"
            f"<code>{err_msg}</code>"
        )
        send_telegram_alert(alert)
        raise RuntimeError(f"[{platform_label}] Token expired: {err_msg}")

    err_msg = data.get("error", {}).get("message", str(data))
    raise RuntimeError(f"[{platform_label}] Meta API error ({resp.status_code}): {err_msg}")


def upload_to_facebook_reel(
    page_id: str, page_token: str, video_path: str, caption: str, api_version: str = "v27.0"
) -> str:
    # Step 1: Initialize Reel upload
    init_url = f"https://graph.facebook.com/{api_version}/{page_id}/video_reels"
    init_resp = requests.post(
        init_url,
        data={
            "upload_phase": "start",
            "access_token": page_token,
        },
        timeout=30,
    )
    init_data = handle_meta_response("Facebook", init_resp)
    video_id = init_data.get("video_id")
    upload_url = init_data.get("upload_url") or f"https://rupload.facebook.com/video-upload/{api_version}/{video_id}"

    if not video_id:
        raise RuntimeError(f"Facebook video_id missing in start response: {init_data}")

    # Step 2: Upload binary video file
    file_size = os.path.getsize(video_path)
    with open(video_path, "rb") as f:
        up_resp = requests.post(
            upload_url,
            headers={
                "Authorization": f"OAuth {page_token}",
                "offset": "0",
                "file_size": str(file_size),
            },
            data=f,
            timeout=240,
        )
    handle_meta_response("Facebook Upload", up_resp)

    # Step 3: Finish / Publish Reel
    finish_resp = requests.post(
        init_url,
        data={
            "access_token": page_token,
            "video_id": video_id,
            "upload_phase": "finish",
            "video_state": "PUBLISHED",
            "description": caption,
        },
        timeout=60,
    )
    finish_data = handle_meta_response("Facebook Publish", finish_resp)
    return str(finish_data.get("post_id") or video_id)


def upload_to_instagram_reel(
    ig_user_id: str, page_token: str, public_video_url: str, caption: str, api_version: str = "v27.0"
) -> str:
    # Step 1: Create media container
    create_url = f"https://graph.facebook.com/{api_version}/{ig_user_id}/media"
    create_resp = requests.post(
        create_url,
        data={
            "media_type": "REELS",
            "video_url": public_video_url,
            "caption": caption,
            "access_token": page_token,
        },
        timeout=60,
    )
    create_data = handle_meta_response("Instagram Container", create_resp)
    creation_id = create_data.get("id")
    if not creation_id:
        raise RuntimeError(f"Instagram creation_id missing: {create_data}")

    # Step 2: Poll container status until FINISHED
    status_url = f"https://graph.facebook.com/{api_version}/{creation_id}"
    for _ in range(30):
        time.sleep(5)
        st_resp = requests.get(
            status_url,
            params={"fields": "status_code,status", "access_token": page_token},
            timeout=30,
        )
        st_data = handle_meta_response("Instagram Status", st_resp)
        code = st_data.get("status_code")
        if code == "FINISHED":
            break
        if code == "ERROR":
            raise RuntimeError(f"Instagram media processing failed: {st_data}")

    # Step 3: Publish Reel
    pub_url = f"https://graph.facebook.com/{api_version}/{ig_user_id}/media_publish"
    pub_resp = requests.post(
        pub_url,
        data={
            "creation_id": creation_id,
            "access_token": page_token,
        },
        timeout=60,
    )
    pub_data = handle_meta_response("Instagram Publish", pub_resp)
    return str(pub_data.get("id") or creation_id)


def make_direct_gdrive_url(source: str) -> str:
    file_id = extract_gdrive_file_id(source)
    if file_id:
        return f"https://drive.google.com/uc?export=download&id={file_id}"
    return source


def main() -> None:
    video_source = os.getenv("VIDEO_SOURCE", "").strip()
    caption = os.getenv("REEL_CAPTION", "Chembarathi Animated Reel #malayalam #reels").strip()
    fb_page_id = os.getenv("FB_PAGE_ID", "").strip()
    fb_token = os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    api_version = os.getenv("META_API_VERSION", "v27.0").strip()

    if not video_source:
        print("Error: VIDEO_SOURCE environment variable is required (Google Drive link, direct URL, or local file path).")
        sys.exit(1)

    if not fb_page_id or not fb_token:
        msg = "❌ <b>Meta Upload Failed:</b> FB_PAGE_ID അല്ലെങ്കിൽ FB_PAGE_ACCESS_TOKEN സെറ്റ് ചെയ്തിട്ടില്ല."
        send_telegram_alert(msg)
        print(msg)
        sys.exit(1)

    local_video = download_video_from_source(video_source, "reel_to_post.mp4")
    print(f"Video ready locally: {local_video} ({os.path.getsize(local_video)} bytes)")

    fb_result = upload_to_facebook_reel(fb_page_id, fb_token, local_video, caption, api_version=api_version)
    print(f"Uploaded to Facebook Page ({fb_page_id}): {fb_result}")

    if ig_user_id:
        public_url = make_direct_gdrive_url(video_source)
        ig_result = upload_to_instagram_reel(ig_user_id, fb_token, public_url, caption, api_version=api_version)
        print(f"Uploaded to Instagram ({ig_user_id}): {ig_result}")
    else:
        print("IG_USER_ID not set yet; skipped Instagram upload (Facebook Page uploaded successfully).")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Fatal error in meta_upload.py: {exc}")
        sys.exit(1)
