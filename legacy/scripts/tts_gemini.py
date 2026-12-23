#!/usr/bin/env python3
"""Gemini TTS (Google AI Studio key in GEMINI_API_KEY). Returns a 24 kHz mono WAV."""
import base64, json, os, time, urllib.request

def gemini_tts(text, out_wav, voice="Algenib", style="", model="gemini-3.8-flash-tts"):
    part = {"text": text}
    if style:
        part["speech_metadata"] = {"style": style}
    body = {"contents": [{"role": "user", "parts": [part]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"voice": voice}}}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"})
    last = None
    for attempt in range(5):
        try:
            r = json.loads(urllib.request.urlopen(req, timeout=180).read())
            data = r["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
            with open(out_wav, "wb") as f:
                f.write(base64.b64decode(data))
            return
        except Exception as e:  # rate limits on the free tier: wait and retry
            last = e
            time.sleep(20 * (attempt + 1))
    raise RuntimeError(f"gemini tts failed: {last}")
