import argparse
from pathlib import Path

from PIL import Image

parser = argparse.ArgumentParser(description="裁出源页上的勘误证据。坐标以原图千分比计。")
parser.add_argument("page", type=int, choices=range(96, 124))
parser.add_argument("key", type=int)
parser.add_argument("top", type=int)
parser.add_argument("bottom", type=int)
args = parser.parse_args()
if not 0 <= args.top < args.bottom <= 1000:
    parser.error("裁切范围超出原图边界")
batch = Path(__file__).resolve().parent
with Image.open(batch / "original" / f"P-{args.page:03d}.png") as original:
    width, height = original.size
    image = original.crop((width * 5 // 100, height * args.top // 1000,
                           width * 96 // 100, height * args.bottom // 1000))
    image.save(batch / "evidence" / f"04-{args.key:03d}.png")
