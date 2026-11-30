import argparse
import csv
import json
from pathlib import Path

BATCH = Path(__file__).resolve().parent
FIELDS = (
    "PDF页", "原印页", "章与节", "源范围", "源码", "逐页草稿",
    "OCR运行记录", "原图", "校订复查", "复查重点", "实际起稿来源",
)


def main():
    parser = argparse.ArgumentParser(description="检查逐页来源记录并写入第 04 批页表。")
    parser.add_argument("page", type=int, choices=range(96, 124), metavar="PDF页")
    parser.add_argument("section")
    parser.add_argument("scope")
    parser.add_argument("review")
    parser.add_argument("--run", default="ocr/96-123/OCR运行记录.json")
    parser.add_argument("--draft-dir", default="ocr/pages")
    args = parser.parse_args()
    basename = f"P-{args.page:03d}"
    source = f"pages/{basename}.tex"
    draft = f"{args.draft_dir}/{basename}.md"
    image = f"original/{basename}.png"
    for path in (source, draft, args.run, image):
        if not (BATCH / path).is_file() or not (BATCH / path).stat().st_size:
            parser.error(f"缺少文件或文件为空：{path}")
    run = json.loads((BATCH / args.run).read_text(encoding="utf-8-sig"))
    if args.page not in run["pages"] or not Path(run["raw_markdown"]).is_file():
        parser.error("本页不在 OCR 运行记录中，或该次原始输出缺失")
    tex = (BATCH / source).read_text(encoding="utf-8-sig")
    expected = (f"\\SourcePage{{{args.page:03d}}}{{{args.page - 18}}}",
                f"\\SourceBoundary{{{args.page:03d}}}{{{args.page - 18}}}")
    if not tex.startswith(expected):
        parser.error("正文页标与源 PDF 页号不符")
    table = BATCH / "页表.tsv"
    with table.open(encoding="utf-8-sig", newline="") as file:
        rows = {int(row[0]): row for row in list(csv.reader(file, delimiter="\t"))[1:]}
    rows[args.page] = (
        args.page, args.page - 18, args.section, args.scope, source, draft,
        args.run, image, "已对图", args.review, "本批 Marker 草稿",
    )
    temporary = table.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, delimiter="\t")
        writer.writerow(FIELDS)
        writer.writerows(rows[page] for page in sorted(rows))
    temporary.replace(table)


if __name__ == "__main__":
    main()
