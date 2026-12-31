"""Upgrade an existing CodeMap 3.3 gallery without touching its AI content."""
import argparse
from pathlib import Path
import hashlib

OLD_JS = "1f19f29d6702120061edcb8cd88b0001a9cdd86f3f8c3784e7cb144e79291501"


def upgrade(path):
    script = Path(__file__).resolve().parents[1] / "src/ai/guide_ui.js"
    html = path.read_text(encoding="utf-8")
    prefix, marker, tail = html.rpartition("<script>")
    old, closing, suffix = tail.partition("</script>")
    if not marker or not closing or hashlib.sha256(old.encode()).hexdigest() != OLD_JS:
        raise SystemExit("Expected an unmodified V3.3 gallery. Original left unchanged.")
    destination = path.with_name(path.stem + "_Back.html")
    with destination.open("x", encoding="utf-8") as out:
        out.write(prefix + marker + script.read_text(encoding="utf-8") + closing + suffix)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gallery", type=Path)
    print(upgrade(parser.parse_args().gallery))
