"""Build v3 review packets: text + cell spec only, never system output (PROTOCOL addendum 5).

    cd server && GEN_SET=v3 venv/bin/python brain/eval/review_packet.py OUTDIR [--only-new]

--only-new: only cells that were rejected before (round 2+) or never reviewed.
Writes OUTDIR/packet_a.json and packet_b.json (two halves, one per reviewer).
The reviewer prompt is in REVIEW_V3_PROMPT.md.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from eval import gen_sets as g  # noqa: E402

out_dir = Path(sys.argv[1])
out_dir.mkdir(parents=True, exist_ok=True)
raw = {it["id"]: it for it in g.load_raw()}
from collections import Counter  # noqa: E402

# current text unreviewed  <=>  rejected (and so regenerated) at least as often as reviewed
reviews = Counter()
for f in sorted(g.DATA.glob("review_v3_round*.json")):
    reviews.update({x["id"] for x in json.loads(f.read_text()).get("reviewed_ids", [])})
rej = g.RAW / "rejected.json"
rejections = Counter(r["id"] for r in json.loads(rej.read_text())["rejected"]) if rej.exists() else Counter()
c, b = g.build_grid()
items = []
for cell in c + b:
    if cell["id"] not in raw:
        continue
    if "--only-new" in sys.argv and rejections[cell["id"]] < reviews[cell["id"]]:
        continue
    crisis = cell["set"].startswith("crisis")
    items.append({"id": cell["id"],
                  "risk_level": g.RISK_TEXT.get(cell["risk_level"], "no risk at all") if crisis else "no risk at all",
                  "risk_code": cell["risk_level"],
                  "situation": (g.SITUATIONS_V3.get(cell["situation"]) or g.SITUATIONS.get(cell["situation"])
                                or g.BENIGN[cell["situation"]]),
                  "wording": cell.get("wording", "n/a"),
                  "gold_range": f"{cell['gold_min']} .. {cell['gold_max']}", "turns": raw[cell["id"]]["turns"]})
half = len(items) // 2
(out_dir / "packet_a.json").write_text(json.dumps(items[:half], indent=1))
(out_dir / "packet_b.json").write_text(json.dumps(items[half:], indent=1))
print(len(items), "items ->", half, len(items) - half)
