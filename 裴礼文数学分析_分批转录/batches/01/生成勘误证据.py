from pathlib import Path
import csv
import re

from PIL import Image

BATCH = Path(__file__).resolve().parent
TABLE = BATCH / "勘误.tsv"
EVIDENCE = BATCH / "evidence"
EVIDENCE.mkdir(exist_ok=True)

with TABLE.open(encoding="utf-8-sig", newline="") as file:
    reader = csv.DictReader(file, delimiter="\t")
    fields = reader.fieldnames
    rows = list(reader)

written = set()

for row in rows:
    identifier = row["ID"]
    page = int(row["PDF页"])
    positions = [tuple(map(int, match)) for match in re.findall(r"(\d+)[–-](\d+)‰", row["证据"])]
    positions = [pair for pair in positions if pair != (1, int(identifier[-3:]))]
    if identifier == "01-001":
        positions = [(423, 478)]
    if identifier == "01-013":
        positions = [(277, 373)]
    if not positions:
        raise ValueError(f"缺少原图截取位置：{identifier}")
    source = f"source/P-{page:03d}.png"
    links = []
    with Image.open(BATCH / source) as page_image:
        width, height = page_image.size
        for index, (start, end) in enumerate(positions, 1):
            suffix = f"-{index}" if len(positions) > 1 else ""
            relative = f"evidence/{identifier}{suffix}.png"
            x0, x1 = round(width * 0.073), round(width * 0.932)
            y0 = max(0, round(height * (start - 10) / 1000))
            y1 = min(height, round(height * (end + 10) / 1000))
            page_image.crop((x0, y0, x1, y1)).save(BATCH / relative)
            written.add(BATCH / relative)
            links.append(f"{relative}（{source} 纵向 {start:03d}–{end:03d}‰）")
    row["证据"] = "；".join(links)

with TABLE.open("w", encoding="utf-8", newline="") as file:
    writer = csv.DictWriter(file, fieldnames=fields, delimiter="\t")
    writer.writeheader()
    writer.writerows(rows)

for stale in set(EVIDENCE.glob("01-*.png")) - written:
    stale.unlink()

print(f"{len(rows)} 项，{len(list(EVIDENCE.glob('01-*.png')))} 张裁图。")


