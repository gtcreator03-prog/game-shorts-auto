import os
import io
import subprocess
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaFileUpload

CLIENT_ID = os.environ["YT_CLIENT_ID"]
CLIENT_SECRET = os.environ["YT_CLIENT_SECRET"]
REFRESH_TOKEN = os.environ["YT_REFRESH_TOKEN"]
FOLDER_ID = os.environ["DRIVE_FOLDER_ID"]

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
    ffmpeg_cmd = [
        "ffmpeg", "-y", "-i", "raw.mp4", "-t", "58",
        "-lavfi",
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,boxblur=20:5,crop=1080:1920[bg];"
        "[0:v]scale=1080:-2[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2",
        "-c:v", "libx264", "-preset", "fast", "-c:a", "aac", "short.mp4"
    ]
    subprocess.run(ffmpeg_cmd, check=True)

    title = os.path.splitext(file_name)[0] + " #Shorts #Gaming"
    body = {
        "snippet": {
            "title": title[:100],
            "description": "Epic gameplay highlight! #Shorts #MLBB #PUBG #Gaming",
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
