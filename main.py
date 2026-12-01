import os
import json
import subprocess
import requests
from gtts import gTTS
from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_KEY = os.environ["GEMINI_API_KEY"].strip()
PEXELS_KEY = os.environ["PEXELS_API_KEY"].strip()
YT_CLIENT_ID = os.environ["YT_CLIENT_ID"].strip()
YT_CLIENT_SECRET = os.environ["YT_CLIENT_SECRET"].strip()
YT_REFRESH_TOKEN = os.environ["YT_REFRESH_TOKEN"].strip()

def generate_script():
    prompt = """
    Write a viral 30-second YouTube Shorts script in Hindi (written in Devanagari script) about an amazing psychological fact or life lesson.
    Return ONLY valid JSON with these exact keys:
    {
      "title": "Catchy Hindi/Hinglish title with #Shorts (max 70 chars)",
      "description": "Short engaging description with 5 hashtags",
      "narration": "Full spoken Hindi script (around 55-65 words, punchy and engaging)",
      "search_query": "2-3 simple English keywords for stock video background (e.g. night city, nature rain, mountains)"
    }
    """
    client = genai.Client(api_key=GEMINI_KEY, http_options={"api_version": "v1beta"})
    res = client.models.generate_content(
        model="models/gemini-3-flash-preview",
        contents=prompt,
        config={"response_mime_type": "application/json"}
    )
    return json.loads(res.text)

def create_voiceover(text, out_audio="voice.mp3"):
    tts = gTTS(text=text, lang="hi", slow=False)
    tts.save("raw_voice.mp3")
    subprocess.run([
        "ffmpeg", "-y", "-i", "raw_voice.mp3",
        "-filter:a", "atempo=1.18",
        out_audio
    ], check=True)

def download_pexels_video(query, out_video="bg.mp4"):
    headers = {"Authorization": PEXELS_KEY}
    urls = [
        f"https://api.pexels.com/videos/search?query={requests.utils.quote(query)}&orientation=portrait&per_page=5",
        "https://api.pexels.com/videos/search?query=nature&orientation=portrait&per_page=5",
        "https://api.pexels.com/videos/popular?per_page=5"
    ]
    videos = []
    for url in urls:
        resp = requests.get(url, headers=headers)
        if resp.status_code != 200:
            print(f"Pexels API error {resp.status_code}: {resp.text}")
            continue
        videos = resp.json().get("videos", [])
        if videos:
            break
    if not videos:
        raise RuntimeError("Pexels API returned no videos. Check PEXELS_API_KEY in GitHub Secrets.")
    video_files = videos[0]["video_files"]
    hd_files = [v for v in video_files if v.get("width", 0) >= 720 and v.get("file_type") == "video/mp4"]
    chosen = hd_files[0] if hd_files else video_files[0]
    vid_data = requests.get(chosen["link"]).content
    with open(out_video, "wb") as f:
        f.write(vid_data)

def assemble_video(bg_video="bg.mp4", audio_file="voice.mp3", final_video="short.mp4"):
    cmd = [
        "ffmpeg", "-y",
        "-stream_loop", "-1", "-i", bg_video,
        "-i", audio_file,
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=brightness=-0.06:contrast=1.1",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", final_video
    ]
    subprocess.run(cmd, check=True)

def upload_to_youtube(video_path, title, description):
    creds = Credentials(
        token=None,
        refresh_token=YT_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=YT_CLIENT_ID,
        client_secret=YT_CLIENT_SECRET
    )
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title[:95],
            "description": description,
            "tags": ["Shorts", "HindiFacts", "Motivation", "Psychology"],
            "categoryId": "22"
        },
        "status": {
            "privacyStatus": "private",
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload(video_path, chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    print("Uploaded Video ID:", response.get("id"))

if __name__ == "__main__":
    data = generate_script()
    print("
    
