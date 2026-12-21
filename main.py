"""Run local support inbox triage and write redacted structured results."""

import json
from pathlib import Path

from src.processor import process_inbox


ROOT = Path(__file__).resolve().parent


def main() -> None:
    source = ROOT / "data" / "client-inbox.json"
    destination = ROOT / "output" / "results.json"
    document = json.loads(source.read_text(encoding="utf-8"))
    results = process_inbox(document)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Processed {len(results)} emails to {destination.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
