from pathlib import Path

import pymupdf
from PIL import Image, ImageOps

BATCH = Path(__file__).resolve().parent
BUILD = BATCH.parents[1] / "build"
OUT = BUILD / "batch-01-preview"
OUT.mkdir(exist_ok=True)

with pymupdf.open(BUILD / "batch-01.pdf") as document:
    thumbs = []
    for index, page in enumerate(document, 1):
        page.get_pixmap(dpi=115, alpha=False).save(OUT / f"render-{index:02d}.png")
        thumb = Image.open(OUT / f"render-{index:02d}.png").convert("RGB")
        thumb.thumbnail((380, 535))
        thumbs.append(ImageOps.expand(thumb, border=1, fill="#bbb"))
    for batch in range(0, len(thumbs), 6):
        cell_width, cell_height = 390, 547
        contact = Image.new("RGB", (3 * cell_width, 2 * cell_height), "#ddd")
        for index, thumb in enumerate(thumbs[batch: batch + 6]):
            contact.paste(thumb, (5 + index % 3 * cell_width, 5 + index // 3 * cell_height))
        contact.save(OUT / f"contact-{batch // 6 + 1}.png")

    for index, page in enumerate(document, 1):
        glyphs = page.get_text("words")
        if not glyphs:
            raise ValueError(f"空输出页：{index}")
        for word in glyphs:
            box = pymupdf.Rect(word[:4])
            if not page.rect.contains(box):
                raise ValueError(f"页面外文字：PDF {index} {box!r}")
    print(f"已渲染全部 {len(document)} 个输出页并检查文字边界。")
