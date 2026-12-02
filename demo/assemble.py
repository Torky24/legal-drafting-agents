import json
import subprocess
import sys
from pathlib import Path

demo = Path(__file__).parent
work, output = Path(sys.argv[1]), Path(sys.argv[2])
marks = json.loads((work / "marks.json").read_text())
narrated = [segment["id"] for segment in json.loads((demo / "narration.json").read_text())]
segments = [segment for segment in narrated if segment in marks]

inputs = ["-f", "concat", "-safe", "0", "-i", str(work / "frames.txt")]
for segment in segments:
    inputs += ["-i", str(demo / "audio" / f"{segment}.mp3")]
delayed = "".join(
    f"[{index}:a]adelay={int(marks[segment])}:all=1[a{index}];" for index, segment in enumerate(segments, 1)
)
mixed = (
    "".join(f"[a{index}]" for index in range(1, len(segments) + 1)) + f"amix=inputs={len(segments)}:normalize=0[audio]"
)

subprocess.run(
    [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        *inputs,
        "-filter_complex",
        delayed + mixed,
        "-map",
        "0:v",
        "-map",
        "[audio]",
        "-vf",
        "fps=30,format=yuv420p",
        "-c:v",
        "libx264",
        "-crf",
        "20",
        "-preset",
        "medium",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-movflags",
        "+faststart",
        str(output),
    ],
    check=True,
)
print(output)
