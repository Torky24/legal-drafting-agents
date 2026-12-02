import os
from pathlib import Path

ROOT = Path(__file__).parent.parent


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        name, separator, value = line.partition("=")
        if separator and not name.strip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


load_env(ROOT / ".env")

MEMORY_ROOT = Path(os.environ.get("MEMORY_ROOT", ROOT / "memory"))
RUNS_ROOT = Path(os.environ.get("RUNS_ROOT", ROOT / "runs"))
EXAMPLES_ROOT = ROOT / "examples"
SAMPLES_ROOT = ROOT / "ai-challenge" / "sample_documents"
RESULTS_ROOT = ROOT / "results"
WEB_ROOT = ROOT / "web"

MODEL = os.environ.get("OPENAI_MODEL", "gpt-6-luna")
USD_PER_MILLION_TOKENS = {
    "gpt-6-luna": {"input": 0.10, "output": 0.50},
    "gpt-6.1-terra": {"input": 1.00, "output": 5.00},
    "gpt-6.1-sol": {"input": 2.00, "output": 10.00},
    "gpt-6-astra": {"input": 10.00, "output": 50.00},
}
