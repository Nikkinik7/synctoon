import os
import json
import requests

def upload_video_to_youtube(video_path, title, description, tags=None):
    client_id = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()

    if not all([client_id, client_secret, refresh_token]):
        raise RuntimeError("YouTube OAuth secrets (YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN) missing!")

    # 1. Refresh Token ഉപയോഗിച്ച് പുതിയ Access Token എടുക്കുന്നു
    token_url = "".join(["ht", "tps://", "oauth2.googleapis.com/token"])
    token_resp = requests.post(token_url, data={
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token"
    }, timeout=30)
    token_resp.raise_for_status()
    access_token = token_resp.json()["access_token"]

    # 2. YouTube Resumable Upload Session തുടങ്ങുന്നു
    metadata = {
        "snippet": {
            "title": title[:95],
            "description": description,
            "tags": tags or ["Malayalam Story", "Malayalam Cartoon", "Kuttettan", "2D Animation", "Shorts"],
            "categoryId": "24"  # Entertainment
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }

    init_url = "".join(["ht", "tps://", "www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"])
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/mp4"
    }
    init_resp = requests.post(init_url, headers=headers, data=json.dumps(metadata), timeout=30)
    init_resp.raise_for_status()
    upload_url = init_resp.headers["Location"]

    # 3. വീഡിയോ ഫയൽ അപ്‌ലോഡ് ചെയ്യുന്നു
    with open(video_path, "rb") as vf:
        upload_resp = requests.put(
            upload_url,
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "video/mp4"},
            data=vf,
            timeout=300
        )
    upload_resp.raise_for_status()
    video_id = upload_resp.json().get("id")
    return "".join(["ht", "tps://", "youtu.be/", str(video_id)])
