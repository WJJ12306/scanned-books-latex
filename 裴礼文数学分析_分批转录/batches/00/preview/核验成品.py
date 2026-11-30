import argparse
import csv
import re
from collections import Counter
from pathlib import Path

import pymupdf

preview = Path(__file__).resolve().parent
batch = preview.parent
roman = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX")
rows = list(csv.DictReader((batch/"目录逐项核验.tsv").open(encoding="utf-8-sig", newline=""), delimiter="\t"))
parser = argparse.ArgumentParser(description="核验第 00 批卷首页及所有目录跳转。")
parser.add_argument("--pdf", type=Path, help="正式合订或其他联编 PDF，同目录须有同名 .aux。")
parser.add_argument("--output", type=Path, help="可选，另存本次 PDF 目的地逐条核验表。")
args = parser.parse_args()
pdf = args.pdf or preview/"detailed.pdf"
out_path = args.output or (batch/"成品目录跳转.tsv" if args.pdf is None else None)
aux = pdf.with_suffix(".aux").read_text(encoding="utf-8")
labels = {}
for line in aux.splitlines():
    m = re.match(r"\\newlabel\{([^{}]+)\}", line)
    dest = re.search(r"\}\{([^{}]+)\}\{[^{}]*\}\}$", line)
    if m and dest:
        labels[m[1]] = dest[1]

with pymupdf.open(pdf) as result:
    destinations = result.resolve_names()
    toc_start = destinations[labels["source:010"]]["page"]
    toc_end = toc_start + 9
    body_start = destinations[labels["ch:1"]]["page"]
    for source in range(1, 19):
        page_index = source-1 if source <= 9 else toc_start+source-10
        assert destinations[labels[f"source:{source:03d}"]]["page"] == page_index, f"卷首页标 {source}"
    assert toc_start >= 9
    assert [result[i].get_label() for i in range(toc_start,toc_end)] == list(roman)
    assert body_start in (toc_end, toc_end+1) and result[body_start].get_label() == "1"
    assert len(rows) == 393
    assert Counter(row["层级"] for row in rows) == Counter(C=7,S=36,H=143,I=171,U=36)
    toc_outline = [(level, page) for level,title,page in result.get_toc() if title == "目录"]
    assert toc_outline == [(1,toc_start+1)], toc_outline
    compiled = []
    for index in range(toc_start,toc_end):
        page = result[index]
        page_rows = [r for r in rows if int(r["目录源PDF页"]) == index-toc_start+10]
        links = page.get_links()
        assert len(links) == len(page_rows), (index+1,len(links),len(page_rows))
        for link, row in zip(links,page_rows,strict=True):
            target = row["目标"]
            name = labels.get(target, target)
            assert result.xref_get_key(link["xref"],"A/S") == ("name","/GoTo")
            assert result.xref_get_key(link["xref"],"A/D") == ("string",name), (row,link)
            landing = destinations[name]
            actual_page = landing["page"]
            landing_y = result[actual_page].rect.height - landing["to"][1]
            assert link["page"] == actual_page, (row,link)
            assert 0 <= landing_y <= result[actual_page].rect.height, (row,landing)
            pdf_page = int(row["正文源PDF页"])
            previous = destinations[labels[f"source:{pdf_page-1:03d}"]]["page"]
            next_page = destinations[labels[f"source:{pdf_page+1:03d}"]]["page"]
            assert max(body_start, previous) <= actual_page <= next_page, (row,actual_page,previous,next_page)
            rect = link["from"]
            assert 40 <= rect.x0 < rect.x1 <= page.rect.width - 40 and 20 <= rect.y0 < rect.y1 <= 805, (row,rect)
            compiled.append((row["目录源PDF页"],row["原目录文案"],row["原印目标页"],row["正文源PDF页"],
                             name,actual_page+1,result[actual_page].get_label(),f"{landing_y:.2f}"))
    print(f"卷首与目录源页锚点 18/18，目录链接 {len(compiled)}/{len(rows)}。")
    if args.pdf is None:
        with pymupdf.open(preview/"baseline.pdf") as baseline:
            original_body_start = next(i for i,p in enumerate(baseline) if p.get_label()=="1")
            assert len(result)-body_start == len(baseline)-original_body_start, "正文总排版页数变化"
            differences = []
            for i in range(len(result)-body_start):
                if result[i+body_start].get_text() != baseline[i+original_body_start].get_text():
                    differences.append(i+1)
            assert not differences, f"正文重新排版差异：{differences}"
            print(f"正文 {len(result)-body_start} 个排版页文本逐页一致。")

if out_path is not None:
    with out_path.open("w",encoding="utf-8",newline="") as f:
        writer = csv.writer(f,delimiter="\t")
        writer.writerow(("目录源PDF页","原目录文案","原印目标页","正文源PDF页","PDF实际内部目标","联编物理页","联编正文页码","目标横行距页顶(pt)"))
        writer.writerows(compiled)
