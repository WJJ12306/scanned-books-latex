import csv
from pathlib import Path
import re

from PIL import Image

BATCH = Path(__file__).resolve().parent
EVIDENCE = BATCH / "evidence"
EVIDENCE.mkdir(exist_ok=True)

with (BATCH / "勘误.tsv").open(encoding="utf-8-sig", newline="") as file:
    for row in csv.DictReader(file, delimiter="\t"):
        for path, image, top, bottom in re.findall(
            r"(evidence/[\w.-]+\.png)（(source/P-\d+\.png) 纵向 (\d+)–(\d+)‰）", row["证据"]
        ):
            with Image.open(BATCH / image) as original:
                width, height = original.size
                original.crop((0, height * int(top) // 1000, width, height * int(bottom) // 1000)).save(BATCH / path)
