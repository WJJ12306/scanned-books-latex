from pathlib import Path
import csv
import re

BATCH = Path(__file__).resolve().parent


def rows(name):
    with (BATCH / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, delimiter="\t"))


expected_pages = set(range(19, 42))
page_table = rows("页表.tsv")
if {int(row["PDF页"]) for row in page_table} != expected_pages or len(page_table) != len(expected_pages):
    raise ValueError("页表缺页或重复")
for row in page_table:
    page = int(row["PDF页"])
    if int(row["原印页"]) != page - 18 or row["校订复查"] != "已对图":
        raise ValueError(f"源 PDF {page} 未通过页表核对")
    for field in ("源码", "逐页草稿", "原图"):
        if not (BATCH / row[field]).is_file():
            raise ValueError(row[field])
if {int(path.stem[2:]) for path in (BATCH / "pages").glob("P-*.tex")} != expected_pages:
    raise ValueError("批次正文页集合不符")

errata = rows("勘误.tsv")
for record in errata:
    paths = re.findall(r"evidence/[^（]+\.png", record["证据"])
    if not paths or not all((BATCH / path).is_file() for path in paths):
        raise ValueError(f"{record['ID']} 缺原图证据")

if not (BATCH / "source/P-042.png").is_file():
    raise ValueError("缺跨批对照原图")
if not (BATCH / "pages/P-041.tex").read_text(encoding="utf-8").rstrip().endswith("的结果，"):
    raise ValueError("PDF 41→42 续接点异常")
if not (BATCH / "交接.md").is_file():
    raise ValueError("缺交接")

links = rows("引用.tsv")
pending = sum(record["状态"].startswith("待后批") for record in links)
print(f"{len(page_table)} 页转录与复查，{len(errata)} 项勘误证据，{len(links)-pending} 处已核链接，{pending} 处待补。")

