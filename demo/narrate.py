import json
import subprocess
import sys
from pathlib import Path

from openai import OpenAI

VOICE = "Speak like an engineer calmly walking a colleague through something they built: warm, unhurried, natural, with small pauses between ideas. Not a presenter voice."

demo = Path(__file__).parent
segments = json.loads((demo / "narration.json").read_text())
wanted = sys.argv[1:] or [segment["id"] for segment in segments]
client = OpenAI(timeout=90)
for segment in segments:
    if segment["id"] not in wanted:
        continue
    path = demo / "audio" / f"{segment['id']}.mp3"
    with client.audio.speech.with_streaming_response.create(
        model="gpt-4o-mini-tts", voice="ash", input=segment["text"], instructions=VOICE
    ) as response:
        response.stream_to_file(path)
    length = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
    )
    segment["seconds"] = round(float(length.stdout), 1)
    print(segment["id"], segment["seconds"])
(demo / "narration.json").write_text(json.dumps(segments, indent=1))
