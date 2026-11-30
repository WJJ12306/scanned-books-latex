import argparse
import csv
import json
from pathlib import Path
import re
import sys

BATCH = Path(__file__).resolve().parent
RUN_GROUPS = [(42, 45), (46, 51), (52, 57), (58, 63), (64, 72)]
FIELDS = ["PDF页", "原印页", "章与节", "源范围", "源码", "逐页草稿", "OCR运行记录",
          "原图", "校订复查", "复查重点", "实际起稿来源"]


def read(path):
    return path.read_text(encoding="utf-8-sig")


def main():
    parser = argparse.ArgumentParser(description="保存单个已用 OCR 起稿并逐式对图的页面。")
    parser.add_argument("page", type=int, choices=range(42, 73), metavar="42…72")
    parser.add_argument("section")
    parser.add_argument("span")
    parser.add_argument("checks")
    parser.add_argument("--run")
    args = parser.parse_args()
    stem = f"P-{args.page:03d}"
    first, last = next((a, b) for a, b in RUN_GROUPS if a <= args.page <= b)
    run = args.run or f"ocr/{first}-{last}/OCR运行记录.json"
    draft = f"ocr/pages/{stem}.md"
    source = f"source/{stem}.png"
    latex = f"pages/{stem}.tex"
    record = json.loads(read(BATCH / run))
    raw = read(Path(record["raw_markdown"]))
    pieces = re.split(r"(?m)^\{(\d+)\}-{48}[ \t]*$", raw)
    drafts = {int(k) + 1: d.strip() for k, d in zip(pieces[1::2], pieces[2::2], strict=True)}
    if list(drafts) != record["pages"] or drafts.get(args.page) != read(BATCH / draft).strip():
        parser.error(f"草稿来源与 OCR 原始输出不一致：{draft}")
    if not (BATCH / source).is_file():
        parser.error(f"没有原图：{source}")
    edit = sys.stdin.read().strip("\n\ufeff") + "\n"
    anchor = rf"^\s*\\Source(?:Page|Boundary)\{{{args.page:03d}\}}\{{{args.page-18}\}}"
    if not re.search(anchor, edit):
        parser.error(f"源页锚点与页码不一致：{stem}")
    (BATCH / latex).write_text(edit, encoding="utf-8", newline="\n")
    table = BATCH / "页表.tsv"
    rows = {}
    if table.is_file():
        rows = {int(row[0]): row for row in
                list(csv.reader(read(table).splitlines(), delimiter="\t"))[1:]}
    rows[args.page] = [args.page, args.page - 18, args.section, args.span, latex,
                       draft, run, source, "已逐字逐式对图", args.checks,
                       "本批 Marker 草稿，经 AI 对原图校订"]
    with table.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter="\t")
        writer.writerow(FIELDS)
        writer.writerows(rows[k] for k in sorted(rows))
    last = next(n - 1 for n in range(42, 74) if n not in rows)
    status = "# 第 02 批断点\n\n"
    status += f"- 已逐页校订 PDF 42–{last}。各页草稿、运行记录、原图和复核重点见页表。\n"
    status += (f"- 下一步从 PDF {last + 1} 继续，先读取本轮该页 OCR 草稿和原图。\n"
               if last < 72 else "- 下一步完成联编、引用和批末接缝验收。\n")
    status += "- 定位前批两条待补段落见第 01 批交接，回填信息见本批前批补链表。\n"
    (BATCH / "断点.md").write_text(status, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
