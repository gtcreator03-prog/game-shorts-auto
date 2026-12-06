import os
import io
import json
import urllib.request
import subprocess
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaFileUpload

CLIENT_ID = os.environ["YT_CLIENT_ID"]
CLIENT_SECRET = os.environ["YT_CLIENT_SECRET"]
REFRESH_TOKEN = os.environ["YT_REFRESH_TOKEN"]
FOLDER_ID = os.environ["DRIVE_FOLDER_ID"]
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/youtube.upload"
]

def get_services():
    creds = Credentials(
        None,
        refresh_token=REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        scopes=SCOPES
    )
    drive = build("drive", "v3", credentials=creds)
    youtube = build("youtube", "v3", credentials=creds)
    return drive, youtube

def generate_metadata(file_name):
    base_name = os.path.splitext(file_name)[0]
    default_title = f"{base_name} 🔥 #Shorts #Gaming"
    default_desc = "Epic gameplay highlight! Subscribe for more! #Shorts #MLBB #PUBG #Gaming"

    if not GEMINI_API_KEY:
        return default_title[:100], default_desc

    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
        prompt = (
            f"Create a short, catchy, viral YouTube Shorts title (under 70 characters, include 1-2 emojis and #Shorts) "
            f"and a 2-line description with trending MLBB/PUBG gaming hashtags for a gameplay highlight file named '{base_name}'. "
            f"Respond ONLY in valid JSON with keys 'title' and 'description'."
        )
        payload = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"}
        }).encode("utf-8")

        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            meta = json.loads(text)
            return meta.get("title", default_title)[:100], meta.get("description", default_desc)
    except Exception as e:
        print(f"Gemini metadata fallback used: {e}")
        return default_title[:100], default_desc

def main():
    drive, youtube = get_services()

    query = f"'{FOLDER_ID}' in parents and mimeType='video/mp4' and trashed=false"
    results = drive.files().list(q=query, pageSize=1, fields="files(id, name)").execute()
    files = results.get("files", [])

    if not files:
        print("No new videos found in Google Drive.")
        return

    file_id = files[0]["id"]
    file_name = files[0]["name"]
    print(f"Downloading: {file_name}")

    request = drive.files().get_media(fileId=file_id)
    with io.FileIO("raw.mp4", "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()

    print("Editing video to 9:16 Shorts format...")
    if os.path.exists("bgm.mp3"):
        print("Mixing background music (bgm.mp3)...")
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-i", "raw.mp4",
            "-stream_loop", "-1", "-i", "bgm.mp3",
            "-t", "58",
            "-filter_complex",
            "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,boxblur=20:5,crop=1080:1920[bg];"
            "[0:v]scale=1080:-2[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2[v];"
            "[0:a]volume=1.0[a0];"
            "[1:a]volume=0.25[a1];"
            "[a0][a1]amix=inputs=2:duration=first:dropout_transition=2[a]",
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "fast", "-c:a", "aac", "-shortest", "short.mp4"
        ]
    else:
        ffmpeg_cmd = [
            "ffmpeg", "-y", "-i", "raw.mp4", "-t", "58",
            "-lavfi",
            "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,boxblur=20:5,crop=1080:1920[bg];"
            "[0:v]scale=1080:-2[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2",
            "-c:v", "libx264", "-preset", "fast", "-c:a", "aac", "short.mp4"
        ]
    subprocess.run(ffmpeg_cmd, check=True)

    title, description = generate_metadata(file_name)
    print(f"Title: {title}")

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "categoryId": "20"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }

    print("Uploading to YouTube...")
    media = MediaFileUpload("short.mp4", chunksize=-1, resumable=True, mimetype="video/mp4")
    upload_req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = upload_req.execute()
    print(f"Uploaded successfully! Video ID: {response['id']}")

    drive.files().update(fileId=file_id, body={"trashed": True}).execute()
    print("Moved original file to Drive Trash.")

if __name__ == "__main__":
    main()
