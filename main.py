import os
import json
import asyncio
import subprocess
import requests
import edge_tts
from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
PEXELS_KEY = os.environ["PEXELS_API_KEY"]
YT_CLIENT_ID = os.environ["YT_CLIENT_ID"]
YT_CLIENT_SECRET = os.environ["YT_CLIENT_SECRET"]
YT_REFRESH_TOKEN = os.environ["YT_REFRESH_TOKEN"]

def generate_script():
    prompt = """
    Write a viral 30-second YouTube Shorts script in Hindi (written in Devanagari script) about an amazing psychological fact or life lesson.
    Return ONLY valid JSON with these exact keys:
    {
      "title": "Catchy Hindi/Hinglish title with #Shorts (max 70 chars)",
      "description": "Short engaging description with 5 hashtags",
      "narration": "Full spoken Hindi script (around 55-65 words, punchy and engaging)",
      "search_query": "2-3 English keywords for vertical stock video background (e.g. night city rain, dark motivation, nature mountain)"
    }
    """
    for api_ver in ["v1beta", "v1"]:
        try:
            client = genai.Client(api_key=GEMINI_KEY, http_options={"api_version": api_ver})
            available_models = []
            for m in client.models.list():
                name = getattr(m, "name", "")
                if "flash" in name.lower() and "image" not in name.lower() and "audio" not in name.lower():
                    available_models.append(name)
            print(f"API {api_ver} available flash models:", available_models)
            
            candidates = ["models/gemini-3-flash-preview", "models/gemini-3.0-flash"] + available_models
            seen = set()
            for model_name in candidates:
                if model_name in seen:
                    continue
                seen.add(model_name)
                try:
                    print(f"Trying {model_name} on {api_ver}...")
                    res = client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config={"response_mime_type": "application/json"}
                    )
                    return json.loads(res.text)
                except Exception as e:
                    print(f"Failed {model_name}: {e}")
        except Exception as e:
            print(f"Client {api_ver} error: {e}")
    raise RuntimeError("No working Gemini model found for this API key.")

async def create_voiceover(text, out_audio="voice.mp3"):
    communicate = edge_tts.Communicate(text, voice="hi-IN-MadhurNeural", rate="+8%")
    await communicate.save(out_audio)

def download_pexels_video(query, out_video="bg.mp4"):
    headers = {"Authorization": PEXELS_KEY}
    url = f"https://api.pexels.com/videos/search?query={query}&orientation=portrait&per_page=5"
    r = requests.get(url, headers=headers).json()
    videos = r.get("videos", [])
    if not videos:
        r = requests.get("https://api.pexels.com/videos/search?query=abstract+dark&orientation=portrait&per_page=3", headers=headers).json()
        videos = r.get("videos", [])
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
    print("Script generated:", data["title"])
    asyncio.run(create_voiceover(data["narration"]))
    download_pexels_video(data["search_query"])
    assemble_video()
    upload_to_youtube("short.mp4", data["title"], data["description"])
    
