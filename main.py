import os
import json
import random
import asyncio
import requests
import subprocess
import edge_tts
from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
PEXELS_KEY = os.environ.get("PEXELS_API_KEY", "").strip()
YT_CLIENT_ID = os.environ.get("YT_CLIENT_ID", "").strip()
YT_CLIENT_SECRET = os.environ.get("YT_CLIENT_SECRET", "").strip()
YT_REFRESH_TOKEN = os.environ.get("YT_REFRESH_TOKEN", "").strip()

def generate_script():
    import time
    client = genai.Client(api_key=GEMINI_API_KEY)
    topics = [
        "dark psychology facts about human behavior in Hindi",
        "mind-blowing psychology facts about overthinking and silence in Hindi",
        "powerful stoic life lessons for success in Hindi",
        "shocking human brain facts in Hindi"
    ]
    prompt = f"""Write a viral 35-second YouTube Shorts script in natural conversational Hindi (Devanagari script, mix common English words naturally like mind, focus, psychology).
Topic: {random.choice(topics)}
Return ONLY valid JSON with these exact keys:
{{
  "title": "Catchy Hindi title under 85 chars with 1 emoji #Shorts",
  "description": "Engaging 2-line Hindi description with hashtags #Shorts #PsychologyFacts #HindiFacts",
  "narration": "Full spoken Hindi script (65 to 85 words, natural pauses with commas and full stops, no emojis or brackets)",
  "search_queries": ["dark moody city night rain", "person thinking alone silhouette", "abstract cosmos stars motion"]
}}"""
    for model_name in ["gemini-3.1-pro-preview", "gemini-3.8-flash", "gemini-3.1-pro-preview"]:
        for attempt in range(2):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config={"response_mime_type": "application/json"}
                )
                return json.loads(resp.text)
            except Exception as e:
                print(f"Model {model_name} attempt {attempt+1} failed: {e}")
                time.sleep(10)

    print("Using built-in high-retention Hindi script fallback due to API spike.")
    fallbacks = [
        {
            "title": "जो लोग कम बोलते हैं उनकी ये 3 बातें जान लो 🧠 #Shorts",
            "description": "Psychology says silent people notice everything. #Shorts #PsychologyFacts #HindiFacts",
            "narration": "साइकोलॉजी कहती है कि जो लोग बहुत कम बोलते हैं, उनका दिमाग सबसे तेज़ चलता है। ऐसे लोग हर छोटी बात को नोटिस करते हैं, लेकिन रिएक्ट तभी करते हैं जब ज़रूरत हो। वे दिखावे से दूर रहते हैं और अपनी एनर्जी सिर्फ अपने लक्ष्य पर लगाते हैं। अगर आप भी शांत रहना पसंद करते हैं, तो यह आपकी सबसे बड़ी ताकत है।",
            "search_queries": ["dark moody city night rain", "person thinking alone silhouette", "abstract cosmos stars motion"]
        },
        {
            "title": "Overthinking को 30 सेकंड में कैसे रोकें? 🛑 #Shorts",
            "description": "Stop overthinking with this simple psychological trick. #Shorts #Mindset #HindiFacts",
            "narration": "जब आपका दिमाग एक ही बात को बार-बार सोचने लगे, तो समझ जाइए कि आप भविष्य को कंट्रोल करने की कोशिश कर रहे हैं। साइकोलॉजी के अनुसार, लिखने से दिमाग का तनाव तुरंत आधा हो जाता है। जो भी डर मन में चल रहा है, उसे एक कागज़ पर लिख दें। आपका दिमाग शांत हो जाएगा और फोकस वापस आ जाएगा।",
            "search_queries": ["night rain window aesthetic", "lonely man walking night city", "stars galaxy dark sky"]
        }
    ]
    return random.choice(fallbacks)

def _build_srt_from_text(text, total_duration, out_srt):
    words = text.split()
    if not words:
        return
    chunk_size = 4
    chunks = [" ".join(words[i:i+chunk_size]) for i in range(0, len(words), chunk_size)]
    sec_per_chunk = total_duration / len(chunks)
    def fmt(t):
        h = int(t // 3600)
        m = int((t % 3600) // 60)
        s = int(t % 60)
        ms = int((t - int(t)) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    with open(out_srt, "w", encoding="utf-8") as f:
        for idx, ch in enumerate(chunks):
            st = idx * sec_per_chunk
            et = (idx + 1) * sec_per_chunk
            f.write(f"{idx+1}\n{fmt(st)} --> {fmt(et)}\n{ch}\n\n")

def _get_audio_duration(path):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path
    ]).decode().strip()
    return float(out)

async def _edge_tts_try(text, out_audio):
    for v in ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"]:
        try:
            comm = edge_tts.Communicate(text, voice=v)
            await comm.save(out_audio)
            if os.path.exists(out_audio) and os.path.getsize(out_audio) > 5000:
                return True
        except Exception as e:
            print(f"Edge TTS {v} blocked/failed:", e)
    return False

def create_voiceover(text, out_audio="voice.mp3", out_srt="subs.srt"):
    client = genai.Client(api_key=GEMINI_API_KEY)
    tts_ok = False
    for tts_model in ["gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"]:
        try:
            resp = client.models.generate_content(
                model=tts_model,
                contents=f"Read this Hindi script in a deep, natural, engaging human storyteller voice with natural pauses:\n{text}",
                config={
                    "response_modalities": ["AUDIO"],
                    "speech_config": {
                        "voice_config": {
                            "prebuilt_voice_config": {"voice_name": "Charon"}
                        }
                    }
                }
            )
            part = resp.candidates[0].content.parts[0]
            if hasattr(part, "inline_data") and part.inline_data.data:
                with open("raw_voice.wav", "wb") as wf:
                    wf.write(part.inline_data.data)
                subprocess.run(["ffmpeg", "-y", "-i", "raw_voice.wav", "-ar", "44100", "-ac", "2", "-b:a", "192k", out_audio], check=True)
                tts_ok = True
                print(f"Gemini Studio Voiceover generated using {tts_model}.")
                break
        except Exception as e:
            print(f"Gemini TTS {tts_model} skipped:", e)

    if not tts_ok:
        tts_ok = asyncio.run(_edge_tts_try(text, out_audio))

    if not tts_ok:
        print("Using tuned gTTS fallback...")
        from gtts import gTTS
        gTTS(text=text, lang="hi", slow=False).save("raw_gtts.mp3")
        subprocess.run([
            "ffmpeg", "-y", "-i", "raw_gtts.mp3",
            "-af", "asetrate=24000*0.92,aresample=24000,atempo=1.14,acompressor=threshold=-18dB:ratio=3:attack=5:release=50",
            "-b:a", "192k", out_audio
        ], check=True)

    dur = _get_audio_duration(out_audio)
    _build_srt_from_text(text, dur, out_srt)
    print(f"Voiceover ({dur:.1f}s) & Subtitles ready.")

def download_file(url, dest, headers=None):
    r = requests.get(url, headers=headers or {"User-Agent": "Mozilla/5.0"}, timeout=25)
    if r.status_code == 200 and len(r.content) > 50000:
        with open(dest, "wb") as f:
            f.write(r.content)
        return True
    return False

def get_background_video(queries, out_video="bg.mp4"):
    clips = []
    if PEXELS_KEY:
        headers = {"Authorization": PEXELS_KEY}
        for q in (queries + ["dark aesthetic night", "abstract particles"]):
            if len(clips) >= 3:
                break
            try:
                url = f"https://api.pexels.com/videos/search?query={requests.utils.quote(q)}&orientation=portrait&per_page=5"
                resp = requests.get(url, headers=headers, timeout=15)
                if resp.status_code == 200:
                    for vid in resp.json().get("videos", []):
                        files = [v for v in vid.get("video_files", []) if v.get("file_type") == "video/mp4" and 480 <= v.get("width", 0) <= 1440]
                        if files:
                            clip_path = f"clip_{len(clips)}.mp4"
                            if download_file(files[0]["link"], clip_path):
                                clips.append(clip_path)
                                print(f"Downloaded Pexels clip: {clip_path}")
                                break
                else:
                    print("Pexels API status:", resp.status_code, resp.text[:120])
            except Exception as e:
                print("Pexels error:", e)

    if not clips:
        print("Using high-res cinematic image-to-video fallback...")
        img_urls = [
            "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?w=1080&q=80",
            "https://images.unsplash.com/photo-1507413245164-6160d8298b31?w=1080&q=80",
            "https://images.unsplash.com/photo-1534447677768-be436bb09401?w=1080&q=80"
        ]
        for idx, u in enumerate(img_urls):
            img_p = f"bg_{idx}.jpg"
            c_p = f"clip_{idx}.mp4"
            if download_file(u, img_p):
                subprocess.run([
                    "ffmpeg", "-y", "-loop", "1", "-i", img_p,
                    "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,zoompan=z='min(zoom+0.0012,1.18)':d=300:s=1080x1920:fps=30",
                    "-t", "10", "-c:v", "libx264", "-pix_fmt", "yuv420p", c_p
                ], check=True)
                clips.append(c_p)

    norm_clips = []
    for i, c in enumerate(clips):
        nc = f"norm_{i}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-i", c,
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,eq=brightness=-0.06:contrast=1.12",
            "-t", "12", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", nc
        ], check=True)
        norm_clips.append(nc)

    with open("list.txt", "w") as lf:
        for _ in range(3):
            for nc in norm_clips:
                lf.write(f"file '{nc}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt",
        "-c", "copy", out_video
    ], check=True)
    print("Combined background video ready.")

def assemble_video(bg_video="bg.mp4", audio_file="voice.mp3", srt_file="subs.srt", final_video="short.mp4"):
    vf_filter = "scale=1080:1920"
    if os.path.exists(srt_file) and os.path.getsize(srt_file) > 10:
        vf_filter = f"subtitles={srt_file}:force_style='FontName=Noto Sans Devanagari,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H80000000,BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=65'"
    cmd = [
        "ffmpeg", "-y",
        "-stream_loop", "-1", "-i", bg_video,
        "-i", audio_file,
        "-vf", vf_filter,
        "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", final_video
    ]
    subprocess.run(cmd, check=True)
    print("Final Short video rendered successfully.")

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
            "tags": ["Shorts", "HindiFacts", "Psychology", "Motivation"],
            "categoryId": "22"
        },
        "status": {
            "privacyStatus": "public",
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
    create_voiceover(data["narration"])
    get_background_video(data.get("search_queries", ["dark aesthetic night"]))
    assemble_video()
    upload_to_youtube("short.mp4", data["title"], data["description"])
