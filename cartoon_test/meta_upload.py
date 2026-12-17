import json
import os
import subprocess
import sys
import time
import requests


def send_telegram_alert(text: str) -> None:
    bot_token = (os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("CARTOON_BOT_TOKEN") or "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        print("Telegram alert skipped: bot token or chat id is empty.")
        return
    try:
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        resp = requests.post(
            url,
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=20,
        )
        if not resp.ok:
            print(f"Telegram alert failed ({resp.status_code}): {resp.text}")
    except Exception as exc:
        print(f"Telegram alert exception: {exc}")


def is_token_expired_error(payload: dict, status_code: int) -> bool:
    err = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(err, dict):
        return False
    code = err.get("code")
    subcode = err.get("error_subcode")
    msg = str(err.get("message", "")).lower()
    err_type = str(err.get("type", "")).lower()
    if code == 190 or subcode in (458, 459, 460, 463, 467):
        return True
    if any(k in msg for k in [
        "session has expired", "access token has expired",
        "error validating access token", "invalid oauth access token",
        "token has expired", "user has not authorized application",
    ]):
        return True
    return status_code == 401 and "oauth" in err_type


def handle_meta_response(platform_label: str, resp: requests.Response) -> dict:
    try:
        data = resp.json()
    except Exception:
        data = {"error": {"message": resp.text}}
    if resp.ok and "error" not in data:
        return data
    err_msg = data.get("error", {}).get("message", str(data))
    if is_token_expired_error(data, resp.status_code):
        alert_msg = (
            f"🚨 <b>{platform_label} ടോക്കൺ എക്സ്പയർ ആയി!</b>\n"
            f"Meta Graph API Explorer-ൽ നിന്ന് പുതിയ ടോക്കൺ എടുത്ത് GitHub Secrets-ൽ "
            f"<code>FB_PAGE_ACCESS_TOKEN</code> അപ്‌ഡേറ്റ് ചെയ്യുക.\n<code>{err_msg}</code>"
        )
        send_telegram_alert(alert_msg)
        raise RuntimeError(f"[{platform_label}] Token expired: {err_msg}")
    raise RuntimeError(f"[{platform_label}] Meta API error ({resp.status_code}): {err_msg}")


def upload_to_facebook_reel(
    page_id: str, page_token: str, video_path: str, caption: str, api_version: str = "v22.0"
) -> str:
    init_url = f"https://graph.facebook.com/{api_version}/{page_id}/video_reels"
    init_resp = requests.post(init_url, data={"upload_phase": "start", "access_token": page_token}, timeout=30)
    init_data = handle_meta_response("Facebook Reel Start", init_resp)
    video_id = init_data.get("video_id")
    upload_url = init_data.get("upload_url") or f"https://rupload.facebook.com/video-upload/{api_version}/{video_id}"
    if not video_id:
        raise RuntimeError(f"Facebook video_id missing: {init_data}")

    file_size = os.path.getsize(video_path)
    with open(video_path, "rb") as f:
        up_resp = requests.post(
            upload_url,
            headers={"Authorization": f"OAuth {page_token}", "offset": "0", "file_size": str(file_size)},
            data=f,
            timeout=240,
        )
    handle_meta_response("Facebook Reel Upload", up_resp)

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
    finish_data = handle_meta_response("Facebook Reel Publish", finish_resp)
    return str(finish_data.get("post_id") or video_id)


def upload_to_instagram_reel(
    ig_user_id: str, page_token: str, public_video_url: str, caption: str, api_version: str = "v22.0"
) -> str:
    create_url = f"https://graph.facebook.com/{api_version}/{ig_user_id}/media"
    create_resp = requests.post(
        create_url,
        data={"media_type": "REELS", "video_url": public_video_url, "caption": caption, "access_token": page_token},
        timeout=60,
    )
    create_data = handle_meta_response("Instagram Reel Container", create_resp)
    creation_id = create_data.get("id")
    if not creation_id:
        raise RuntimeError(f"Instagram creation_id missing: {create_data}")

    status_url = f"https://graph.facebook.com/{api_version}/{creation_id}"
    for _ in range(36):
        time.sleep(5)
        st_resp = requests.get(status_url, params={"fields": "status_code,status", "access_token": page_token}, timeout=30)
        st_data = handle_meta_response("Instagram Reel Status", st_resp)
        code = st_data.get("status_code")
        if code == "FINISHED":
            break
        if code == "ERROR":
            raise RuntimeError(f"Instagram media processing failed: {st_data}")

    pub_url = f"https://graph.facebook.com/{api_version}/{ig_user_id}/media_publish"
    pub_resp = requests.post(pub_url, data={"creation_id": creation_id, "access_token": page_token}, timeout=60)
    pub_data = handle_meta_response("Instagram Reel Publish", pub_resp)
    return str(pub_data.get("id") or creation_id)


def get_github_raw_url(rel_path: str, branch: str = "main") -> str:
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    if not repo:
        return ""
    clean = rel_path.replace("\\", "/").lstrip("/")
    return f"https://raw.githubusercontent.com/{repo}/{branch}/{clean}"


def delete_temp_repo_file(rel_path: str) -> None:
    if not os.path.exists(rel_path):
        return
    try:
        subprocess.run(["git", "rm", "-f", rel_path], check=False)
        subprocess.run(["git", "commit", "-m", f"Delete temp published video {rel_path}"], check=False)
        subprocess.run(["git", "push"], check=False)
    except Exception as exc:
        print(f"Temp file cleanup warning: {exc}")


def publish_meta_from_local(
    video_path: str,
    caption: str,
    post_fb: bool = True,
    post_ig: bool = True,
    cleanup_after: bool = True,
) -> dict:
    fb_page_id = os.getenv("FB_PAGE_ID", "").strip()
    fb_token = os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    api_version = os.getenv("META_API_VERSION", "v22.0").strip()
    results = {}

    if post_fb and fb_page_id and fb_token:
        results["fb_post_id"] = upload_to_facebook_reel(fb_page_id, fb_token, video_path, caption, api_version)

    if post_ig and ig_user_id and fb_token:
        raw_url = get_github_raw_url(video_path)
        if raw_url:
            results["ig_post_id"] = upload_to_instagram_reel(ig_user_id, fb_token, raw_url, caption, api_version)
        else:
            results["ig_skipped"] = "GITHUB_REPOSITORY env not available."

    if cleanup_after and (results.get("fb_post_id") or results.get("ig_post_id")):
        delete_temp_repo_file(video_path)

    return results
