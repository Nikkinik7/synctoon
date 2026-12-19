import json
import os
import pathlib
import re
import subprocess
import sys
import time
import requests

try:
    from google import genai
except Exception:
    genai = None


def send_telegram_alert(text: str) -> None:
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        print("Telegram alert skipped: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is empty.")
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
            print(f"Telegram alert failed ({resp.status_code}): {resp.text}")
    except Exception as exc:
        print(f"Telegram alert exception: {exc}")


def parse_event_payload() -> dict:
    raw = os.getenv("EVENT_PAYLOAD", "").strip()
    if not raw or raw == "null":
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def resolve_video_source(payload: dict) -> str:
    candidates = [
        os.getenv("VIDEO_SOURCE", ""),
        os.getenv("INPUT_VIDEO_URL", ""),
        str(payload.get("video_source") or ""),
        str(payload.get("video_url") or ""),
        str(payload.get("drive_url") or ""),
        str(payload.get("url") or ""),
    ]
    for item in candidates:
        val = item.strip()
        if val and val.lower() != "null":
            return val

    text_candidates = [
        os.getenv("INPUT_TEXT", ""),
        str(payload.get("text_input") or ""),
        str(payload.get("caption") or ""),
        str(payload.get("title") or ""),
    ]
    for txt in text_candidates:
        m = re.search(r"https?://[^\s]+", txt)
        if m:
            return m.group(0).strip()

    return ""


def resolve_raw_seo_text(payload: dict) -> str:
    md_path = (
        os.getenv("SEO_MD_PATH", "").strip()
        or str(payload.get("seo_md_path") or "").strip()
    )
    if md_path and pathlib.Path(md_path).is_file():
        try:
            content = pathlib.Path(md_path).read_text(
                encoding="utf-8", errors="ignore"
            ).strip()
            if content:
                return content
        except Exception as exc:
            print(f"Failed to read SEO_MD_PATH ({md_path}): {exc}")

    candidates = [
        os.getenv("REEL_CAPTION", ""),
        str(payload.get("caption") or ""),
        str(payload.get("title") or ""),
        os.getenv("INPUT_TEXT", ""),
        str(payload.get("text_input") or ""),
    ]
    for item in candidates:
        cleaned = re.sub(r"https?://\S+", "", item).strip()
        if cleaned and cleaned.lower() != "null":
            return cleaned
    return "Chembarathi #malayalam #reels"


def get_gemini_keys() -> list[str]:
    keys = []
    multi = os.getenv("GEMINI_API_KEYS", "").strip()
    if multi:
        for k in multi.split(","):
            if k.strip():
                keys.append(k.strip())
    for env_name in [
        "GEMINI_API_KEY",
        "GEMINI_API_KEY_1",
        "GEMINI_API_KEY_2",
        "GEMINI_API_KEY_3",
        "GEMINI_API_KEY_4",
        "GEMINI_API_KEY_5",
    ]:
        val = os.getenv(env_name, "").strip()
        if val and val not in keys:
            keys.append(val)
    return keys


def fallback_clean_caption(raw_text: str, max_tags: int = 8) -> str:
    text = raw_text or ""
    lines = []
    skip_section = False
    for line in text.splitlines():
        low = line.strip().lower()
        if re.match(
            r"^(#+\s*)?(pinned\s*comment|youtube|yt\s*tags|keywords|seo\s*tags)", low
        ):
            skip_section = True
            continue
        if re.match(
            r"^(#+\s*)?(facebook|instagram|description|caption|reels)", low
        ):
            skip_section = False
            continue
        if skip_section:
            continue
        cleaned_line = re.sub(
            r"^\*+\s*(description|caption|hashtags?|title)\s*:?\s*\*+\s*",
            "",
            line,
            flags=re.I,
        )
        cleaned_line = cleaned_line.replace("**", "").strip()
        if cleaned_line:
            lines.append(cleaned_line)

    merged = "\n".join(lines).strip() or text.strip()
    hashtags = re.findall(r"#[^\s#]+", merged)
    unique_tags = []
    seen = set()
    for t in hashtags:
        tl = t.lower()
        if tl not in seen:
            seen.add(tl)
            unique_tags.append(t)
    unique_tags = unique_tags[:max_tags]

    body = re.sub(r"#[^\s#]+", "", merged)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    if unique_tags:
        return f"{body}\n\n{' '.join(unique_tags)}".strip()
    return body or "Chembarathi #malayalam #reels"


def generate_platform_captions(raw_text: str) -> tuple[str, str, str]:
    keys = get_gemini_keys()
    if not genai or not keys:
        print("Gemini unavailable; using fallback caption cleaner.")
        fb = fallback_clean_caption(raw_text, max_tags=7)
        ig = trim_ig_caption(
            fallback_clean_caption(raw_text, max_tags=10), max_len=2000
        )
        return fb, ig, ""

    prompt = f"""You are a Malayalam social media SEO expert for an animated cartoon Reels page ("Chembarathi").
Read the user's raw SEO notes / Markdown content below and create SEPARATE, clean, high-reach captions for Facebook Reels and Instagram Reels.

STRICT RULES:
1. Return ONLY valid JSON with exactly these 3 keys:
   - "facebook_caption"
   - "instagram_caption"
   - "first_comment"
2. NO English headings, NO labels, NO markdown formatting (do NOT write "Description:", "Caption:", "Facebook:", "Instagram:", "Hashtags:", "Pinned Comment:", "**", "###", etc.). Start directly with the engaging Malayalam hook/content.
3. Do NOT mix YouTube, Facebook, and Instagram descriptions or hashtags together.
4. "facebook_caption": Natural, engaging Malayalam description optimized for Facebook Reels reach + 5 to 8 highly relevant hashtags at the very end.
5. "instagram_caption": Natural, engaging Malayalam description optimized for Instagram Reels reach + 8 to 12 highly relevant hashtags at the very end (strictly under 1800 characters total including hashtags).
6. "first_comment": If the input mentions a pinned comment or engagement question, write ONLY that clean Malayalam comment text here (without saying "Pinned Comment:"). Otherwise return "". Never put pinned comment text inside facebook_caption or instagram_caption.

RAW INPUT:
{raw_text[:8000]}
"""

    models = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    for api_key in keys:
        try:
            client = genai.Client(api_key=api_key)
        except Exception:
            continue
        for model_name in models:
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                )
                txt = (resp.text or "").strip()
                txt = re.sub(r"^```(?:json)?\s*", "", txt)
                txt = re.sub(r"\s*```$", "", txt)
                data = json.loads(txt)

                fb_cap = str(data.get("facebook_caption") or "").strip()
                ig_cap = str(data.get("instagram_caption") or "").strip()
                first_comment = str(data.get("first_comment") or "").strip()

                if fb_cap and ig_cap:
                    print(f"Generated clean platform captions using {model_name}.")
                    return (
                        fb_cap,
                        trim_ig_caption(ig_cap, max_len=2000),
                        first_comment,
                    )
            except Exception as exc:
                print(f"Gemini ({model_name}) caption generation failed: {exc}")
                continue

    print("All Gemini attempts failed; using fallback caption cleaner.")
    fb = fallback_clean_caption(raw_text, max_tags=7)
    ig = trim_ig_caption(
        fallback_clean_caption(raw_text, max_tags=10), max_len=2000
    )
    return fb, ig, ""


def trim_ig_caption(caption: str, max_len: int = 2000) -> str:
    text = (caption or "").strip()
    default_tags = "#malayalam #reels"
    if not text:
        return f"Chembarathi {default_tags}"[:max_len]

    if len(text) <= max_len:
        return text

    hashtags = re.findall(r"#[^\s#]+", text)
    body_without_tags = re.sub(r"#[^\s#]+", "", text)
    body_without_tags = re.sub(r"\n{3,}", "\n\n", body_without_tags).strip()

    if not hashtags:
        cut = body_without_tags[: max_len - 3].rsplit(" ", 1)[0].strip()
        return f"{cut or body_without_tags[: max_len - 3].strip()}..."

    tag_block = " ".join(hashtags).strip()
    if len(tag_block) >= max_len:
        return tag_block

    separator = "\n\n"
    available_for_body = max_len - len(tag_block) - len(separator)
    if available_for_body <= 0:
        return tag_block

    if len(body_without_tags) <= available_for_body:
        combined = f"{body_without_tags}{separator}{tag_block}".strip()
        return combined if len(combined) <= max_len else tag_block

    paragraphs = [p.strip() for p in body_without_tags.split("\n\n") if p.strip()]
    kept_paragraphs = []
    for para in paragraphs:
        candidate_body = "\n\n".join(kept_paragraphs + [para])
        if len(candidate_body) <= available_for_body:
            kept_paragraphs.append(para)
        else:
            break

    if kept_paragraphs:
        final_body = "\n\n".join(kept_paragraphs).strip()
    else:
        cut_limit = max(0, available_for_body - 3)
        trimmed = body_without_tags[:cut_limit].rsplit(" ", 1)[0].strip()
        if not trimmed:
            trimmed = body_without_tags[:cut_limit].strip()
        final_body = f"{trimmed}...".strip() if trimmed else ""

    result = f"{final_body}{separator}{tag_block}" if final_body else tag_block
    if len(result) > max_len:
        excess = len(result) - max_len
        if final_body and len(final_body) > excess:
            final_body = final_body[: len(final_body) - excess].strip()
            result = f"{final_body}{separator}{tag_block}".strip()
        if len(result) > max_len:
            result = tag_block

    return result


def extract_gdrive_file_id(url: str) -> str | None:
    patterns = [
        r"/file/d/([a-zA-Z0-9_-]+)",
        r"[?&]id=([a-zA-Z0-9_-]+)",
        r"/d/([a-zA-Z0-9_-]+)",
    ]
    for pat in patterns:
        match = re.search(pat, url)
        if match:
            return match.group(1)
    return None


def make_direct_gdrive_url(source: str) -> str:
    file_id = extract_gdrive_file_id(source)
    if file_id:
        return f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
    return source


def validate_and_repair_video(video_path: str) -> str:
    if not os.path.isfile(video_path) or os.path.getsize(video_path) < 10240:
        raise RuntimeError(
            "വീഡിയോ ഫയൽ ശരിയായി ഡൗൺലോഡ് ആയില്ല (size വളരെ കുറവാണ് / corrupt)."
        )

    with open(video_path, "rb") as f:
        head = f.read(256)
    head_low = head.lower()
    if (
        b"<html" in head_low
        or b"<!doctype" in head_low
        or b"google drive - quota" in head_low
    ):
        raise RuntimeError(
            "Google Drive-ൽ നിന്ന് MP4-ന് പകരം HTML പേജ് ആണ് കിട്ടിയത് (ഫയൽ 'Anyone with the link' ആയി ഷെയർ ചെയ്യുക / quota ചെക്ക് ചെയ്യുക)."
        )

    repaired_path = "reel_clean.mp4"
    try:
        probe = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                video_path,
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                "-y",
                repaired_path,
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if (
            probe.returncode == 0
            and os.path.isfile(repaired_path)
            and os.path.getsize(repaired_path) > 10240
        ):
            print(f"Validated & remuxed video cleanly -> {repaired_path}")
            return repaired_path
        print(f"ffmpeg copy warning: {probe.stderr[:300]}")
    except FileNotFoundError:
        print("ffmpeg not installed; skipping remux check.")
    except Exception as exc:
        print(f"ffmpeg check failed: {exc}")

    return video_path


def download_video_from_source(source: str, output_path: str = "reel_to_post.mp4") -> str:
    source = source.strip()
    if os.path.isfile(source):
        return validate_and_repair_video(source)

    if "drive.google.com" in source or "docs.google.com" in source:
        file_id = extract_gdrive_file_id(source)
        if not file_id:
            raise ValueError(f"Invalid Google Drive URL: {source}")

        session = requests.Session()
        urls_to_try = [
            f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t",
            f"https://drive.google.com/uc?export=download&id={file_id}&confirm=t",
        ]

        downloaded = False
        for dl_url in urls_to_try:
            resp = session.get(dl_url, stream=True, timeout=120)
            if not resp.ok:
                continue
            with open(output_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)
            with open(output_path, "rb") as f:
                head = f.read(128).lower()
            if (
                os.path.getsize(output_path) > 10240
                and b"<html" not in head
                and b"<!doctype" not in head
            ):
                downloaded = True
                break

        if not downloaded:
            raise RuntimeError(
                "Google Drive വീഡിയോ ഡൗൺലോഡ് ചെയ്യാൻ കഴിഞ്ഞില്ല (ഫയൽ 'Anyone with the link' ആയി ഷെയർ ചെയ്തിട്ടുണ്ടോ എന്ന് പരിശോധിക്കുക)."
            )

        return validate_and_repair_video(output_path)

    resp = requests.get(source, stream=True, timeout=120)
    resp.raise_for_status()
    with open(output_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=1024 * 256):
            if chunk:
                f.write(chunk)
    return validate_and_repair_video(output_path)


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
        k in msg
        for k in [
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

    err_msg = data.get("error", {}).get("message", str(data))

    if is_token_expired_error(data, resp.status_code):
        alert_msg = (
            f"🚨 <b>{platform_label} ടോക്കൺ എക്സ്പയർ ആയി!</b>\n"
            f"<b>കാരണം:</b> ടോക്കൺ എക്സ്പയർ ആയതുകൊണ്ടാണ് കണക്ട് ആവാത്തത്.\n"
            f"<b>ചെയ്യേണ്ടത്:</b> Meta Graph API Explorer-ൽ നിന്ന് പുതിയ ടോക്കൺ എടുത്ത് GitHub Secrets-ൽ "
            f"<code>FB_PAGE_ACCESS_TOKEN</code> അപ്‌ഡേറ്റ് ചെയ്യുക.\n"
            f"<code>{err_msg}</code>"
        )
        send_telegram_alert(alert_msg)
        raise RuntimeError(f"[{platform_label}] Token expired: {err_msg}")

    raise RuntimeError(
        f"[{platform_label}] Meta API error ({resp.status_code}): {err_msg}"
    )


def graph_base_url(api_version: str) -> str:
    ver = api_version.strip().lstrip("/")
    if ver:
        return f"https://graph.facebook.com/{ver}"
    return "https://graph.facebook.com"


def rupload_base_url(api_version: str) -> str:
    ver = api_version.strip().lstrip("/")
    if ver:
        return f"https://rupload.facebook.com/video-upload/{ver}"
    return "https://rupload.facebook.com/video-upload"


def post_first_comment_safely(
    platform: str,
    object_id: str,
    page_token: str,
    comment_text: str,
    api_version: str = "",
) -> None:
    if not comment_text.strip():
        return
    base = graph_base_url(api_version)
    url = f"{base}/{object_id}/comments"
    try:
        resp = requests.post(
            url,
            data={"message": comment_text.strip(), "access_token": page_token},
            timeout=30,
        )
        if resp.ok:
            print(f"Posted first comment on {platform} ({object_id}).")
        else:
            print(
                f"Skipped first comment on {platform} ({resp.status_code}): {resp.text[:200]}"
            )
    except Exception as exc:
        print(f"First comment error on {platform}: {exc}")


def upload_to_facebook_reel(
    page_id: str,
    page_token: str,
    video_path: str,
    caption: str,
    api_version: str = "",
) -> str:
    base = graph_base_url(api_version)
    init_url = f"{base}/{page_id}/video_reels"
    init_resp = requests.post(
        init_url,
        data={
            "upload_phase": "start",
            "access_token": page_token,
        },
        timeout=30,
    )
    init_data = handle_meta_response("Facebook Reel Start", init_resp)
    video_id = init_data.get("video_id")
    upload_url = (
        init_data.get("upload_url")
        or f"{rupload_base_url(api_version)}/{video_id}"
    )

    if not video_id:
        raise RuntimeError(f"Facebook video_id missing: {init_data}")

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
    ig_user_id: str,
    page_token: str,
    public_video_url: str,
    caption: str,
    api_version: str = "",
) -> str:
    safe_caption = trim_ig_caption(caption, max_len=2000)
    base = graph_base_url(api_version)
    create_url = f"{base}/{ig_user_id}/media"
    create_resp = requests.post(
        create_url,
        data={
            "media_type": "REELS",
            "video_url": public_video_url,
            "caption": safe_caption,
            "access_token": page_token,
        },
        timeout=60,
    )
    create_data = handle_meta_response("Instagram Reel Container", create_resp)
    creation_id = create_data.get("id")
    if not creation_id:
        raise RuntimeError(f"Instagram creation_id missing: {create_data}")

    status_url = f"{base}/{creation_id}"
    finished = False
    last_status_data = {}
    for attempt in range(60):
        time.sleep(5)
        st_resp = requests.get(
            status_url,
            params={"fields": "status_code,status", "access_token": page_token},
            timeout=30,
        )
        st_data = handle_meta_response("Instagram Reel Status", st_resp)
        last_status_data = st_data
        code = (st_data.get("status_code") or "").upper()
        print(
            f"IG container {creation_id} poll {attempt + 1}/60: code={code} status={st_data.get('status')}"
        )

        if code == "FINISHED":
            finished = True
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(
                f"Instagram media processing failed ({code}): {st_data}"
            )

    if not finished:
        raise RuntimeError(
            f"Instagram media did not finish processing in time (container={creation_id}, last={last_status_data})"
        )

    pub_url = f"{base}/{ig_user_id}/media_publish"
    last_pub_err = None
    for pub_attempt in range(4):
        pub_resp = requests.post(
            pub_url,
            data={
                "creation_id": creation_id,
                "access_token": page_token,
            },
            timeout=60,
        )
        try:
            pub_data = handle_meta_response("Instagram Reel Publish", pub_resp)
            return str(pub_data.get("id") or creation_id)
        except RuntimeError as exc:
            last_pub_err = exc
            msg = str(exc).lower()
            if "token expired" in msg:
                raise
            if (
                "media id is not available" in msg or "not ready" in msg
            ) and pub_attempt < 3:
                print(
                    f"IG publish retry {pub_attempt + 1}/3 after transient error: {exc}"
                )
                time.sleep(8)
                continue
            raise

    raise last_pub_err or RuntimeError("Instagram publish failed")


def main() -> None:
    payload = parse_event_payload()
    video_source = resolve_video_source(payload)
    raw_seo_text = resolve_raw_seo_text(payload)
    fb_page_id = os.getenv("FB_PAGE_ID", "").strip()
    fb_token = os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    api_version = os.getenv("META_API_VERSION", "").strip()

    targets_raw = os.getenv("UPLOAD_TARGETS", "fb,ig").lower()
    targets = {t.strip() for t in targets_raw.split(",") if t.strip()}

    if not video_source:
        msg = "ℹ️ <b>Meta Upload Skipped:</b> വീഡിയോ ലിങ്ക്/Google Drive URL ലഭിച്ചില്ല."
        print(msg)
        send_telegram_alert(msg)
        return

    if not fb_page_id or not fb_token:
        alert_msg = (
            "⚠️ <b>Meta Upload Configuration Missing</b>\n"
            "<code>FB_PAGE_ID</code> അല്ലെങ്കിൽ <code>FB_PAGE_ACCESS_TOKEN</code> GitHub Secrets-ൽ സെറ്റ് ചെയ്തിട്ടില്ല."
        )
        send_telegram_alert(alert_msg)
        print(alert_msg)
        sys.exit(1)

    fb_caption, ig_caption, first_comment = generate_platform_captions(raw_seo_text)

    local_video = download_video_from_source(video_source, "reel_to_post.mp4")
    print(f"Downloaded video: {local_video} ({os.path.getsize(local_video)} bytes)")

    status_lines = []

    if "fb" in targets:
        fb_post_id = upload_to_facebook_reel(
            fb_page_id, fb_token, local_video, fb_caption, api_version=api_version
        )
        print(f"Published to Facebook Page ({fb_page_id}): {fb_post_id}")
        if first_comment:
            post_first_comment_safely(
                "Facebook", fb_post_id, fb_token, first_comment, api_version=api_version
            )
        status_lines.append(
            f"✅ <b>Facebook Reel Published</b> (ID: <code>{fb_post_id}</code>)"
        )
    else:
        print("Facebook skipped by target selection.")

    if "ig" in targets:
        if ig_user_id:
            direct_url = make_direct_gdrive_url(video_source)
            ig_post_id = upload_to_instagram_reel(
                ig_user_id,
                fb_token,
                direct_url,
                ig_caption,
                api_version=api_version,
            )
            print(f"Published to Instagram ({ig_user_id}): {ig_post_id}")
            if first_comment:
                post_first_comment_safely(
                    "Instagram",
                    ig_post_id,
                    fb_token,
                    first_comment,
                    api_version=api_version,
                )
            status_lines.append(
                f"✅ <b>Instagram Reel Published</b> (ID: <code>{ig_post_id}</code>)"
            )
        else:
            print("IG_USER_ID not provided; skipped Instagram upload.")
            status_lines.append(
                "ℹ️ <b>Instagram Skipped:</b> <code>IG_USER_ID</code> സെറ്റ് ചെയ്തിട്ടില്ല."
            )
    else:
        print("Instagram skipped by target selection.")

    if status_lines:
        send_telegram_alert("\n".join(status_lines))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        err_text = str(exc)
        print(f"meta_upload.py failed: {err_text}")
        if "Token expired" not in err_text:
            send_telegram_alert(f"❌ <b>Meta Upload Failed:</b>\n<code>{err_text}</code>")
        sys.exit(1)
