import json
import subprocess
import sys
from pathlib import Path

SPEED = 1.5
CARD_SECONDS = 2.5
PARTS = {
    "approach": "The idea and the agents",
    "nouns": "How it is built",
    "intro": "A live run",
    "results": "Results, limits, production",
}
VIDEO = "fps=8,scale=1920:1080,format=yuv420p,setsar=1"
AUDIO = "aformat=sample_rates=24000:channel_layouts=mono"

demo = Path(__file__).parent
browser, work, master, output = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4]
marks = json.loads((work / "marks.json").read_text())
length = float(
    subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", master],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
)
cuts = [0.0, *(marks[segment] / 1000 for segment in PARTS), length]

cards = []
for number in range(1, len(PARTS) + 1):
    card = work / f"part{number}.png"
    page = f"{(demo / 'slides.html').as_uri()}#part{number}"
    shot = [browser, "--headless", "--no-sandbox", "--hide-scrollbars", "--window-size=1920,1080"]
    subprocess.run([*shot, "--virtual-time-budget=3000", f"--screenshot={card}", page], check=True, capture_output=True)
    cards += ["-loop", "1", "-t", str(CARD_SECONDS), "-i", str(card)]

filters, pieces = [], []
for index, (start, end) in enumerate(zip(cuts, cuts[1:])):
    filters.append(f"[0:v]trim=start={start}:end={end},setpts=(PTS-STARTPTS)/{SPEED},{VIDEO}[v{index}]")
    filters.append(f"[0:a]atrim=start={start}:end={end},asetpts=PTS-STARTPTS,atempo={SPEED},{AUDIO}[a{index}]")
    pieces.append(f"[v{index}][a{index}]")
    if index < len(PARTS):
        filters.append(f"[{index + 1}:v]{VIDEO}[c{index}]")
        filters.append(f"anullsrc=r=24000:cl=mono,atrim=duration={CARD_SECONDS}[s{index}]")
        pieces.append(f"[c{index}][s{index}]")
filters.append(f"{''.join(pieces)}concat=n={len(pieces)}:v=1:a=1[video][audio]")

starts = [0.0, *(cut / SPEED + index * CARD_SECONDS for index, cut in enumerate(cuts[1:-1]))]
ends = [*starts[1:], length / SPEED + len(PARTS) * CARD_SECONDS]
chapters = ";FFMETADATA1\n" + "".join(
    f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(start * 1000)}\nEND={round(end * 1000)}\ntitle={title}\n"
    for title, start, end in zip(["Opening", *PARTS.values()], starts, ends)
)
(work / "chapters.txt").write_text(chapters)

subprocess.run(
    [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        master,
        *cards,
        "-i",
        str(work / "chapters.txt"),
        "-filter_complex",
        ";".join(filters),
        "-map",
        "[video]",
        "-map",
        "[audio]",
        "-map_chapters",
        str(len(PARTS) + 1),
        "-c:v",
        "libx264",
        "-crf",
        "28",
        "-preset",
        "slow",
        "-tune",
        "stillimage",
        "-g",
        "480",
        "-c:a",
        "aac",
        "-b:a",
        "48k",
        "-movflags",
        "+faststart",
        output,
    ],
    check=True,
)
print(output, [round(start) for start in starts])
