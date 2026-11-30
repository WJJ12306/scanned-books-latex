import csv
import json
import re
from collections import Counter
from pathlib import Path

from pypdf import PdfReader

BATCH = Path(__file__).resolve().parent
PREVIEW = BATCH / "preview"
PAGES = set(range(96, 124))


def read_table(name):
    with (BATCH / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, delimiter="\t"))


def check_pages():
    table = read_table("页表.tsv")
    if len(table) != len(PAGES) or {int(row["PDF页"]) for row in table} != PAGES:
        raise ValueError("页表缺页或重复")
    actual = {int(path.stem[2:]) for path in (BATCH / "pages").glob("P-*.tex")}
    if actual != PAGES:
        raise ValueError(f"正文页有增漏：{actual ^ PAGES}")
    sources = {}
    for row in table:
        page = int(row["PDF页"])
        assert int(row["原印页"]) == page - 18
        assert row["校订复查"] == "已对图" and row["实际起稿来源"] == "本批 Marker 草稿"
        for field in ("源码", "逐页草稿", "OCR运行记录", "原图"):
            assert (BATCH / row[field]).stat().st_size
        run = json.loads((BATCH / row["OCR运行记录"]).read_text(encoding="utf-8-sig"))
        assert page in run["pages"] and Path(run["raw_markdown"]).is_file()
        sources[page] = (BATCH / row["源码"]).read_text(encoding="utf-8-sig")
        assert re.match(rf"\\Source(?:Page|Boundary)\{{{page:03d}\}}\{{{page - 18}\}}", sources[page])
    return sources


def check_pdf(sources):
    aux = (PREVIEW / "batch-04.aux").read_text(encoding="utf-8-sig")
    label_pattern = re.compile(
        r"^\\newlabel\{([^}]+)\}\{\{(?:\{[^}]*\}|[^}])*\}\{([^}]+)\}\{[^}]*\}\{([^}]+)\}",
        re.M,
    )
    labels = {name: (printed, dest) for name, printed, dest in label_pattern.findall(aux)}
    assert {name for name in labels if name.startswith("source:")} == {f"source:{page:03d}" for page in PAGES}

    reader = PdfReader(PREVIEW / "batch-04.pdf")
    destinations = reader.named_destinations
    names = {}
    for name, (printed, destination) in labels.items():
        if destination:
            physical = reader.get_destination_page_number(destinations[destination]) + 1
            assert 1 <= physical <= len(reader.pages)
            names[name] = (printed, destination, physical)

    link_pattern = re.compile(r"\\Book(Pending)?Link\{([^}]+)\}\{((?:[^{}]|\{[^{}]*\})+)\}")
    expected = Counter()
    workbook = Counter()
    for page, source in sources.items():
        for pending, label, shown in link_pattern.findall(source):
            if not pending:
                expected[names[label][1]] += 1
            workbook[page, label, re.sub(r"\\CJKunderline\{([^{}]*)\}", r"\1", shown)] += 1
    table = read_table("引用.tsv")
    recorded = Counter((int(row["发出PDF页"]), row["标签"], row["链接字样"]) for row in table)
    assert workbook == recorded, (workbook - recorded, recorded - workbook)

    actual = Counter()
    for page in reader.pages:
        for ref in page.get("/Annots", []):
            annotation = ref.get_object()
            if annotation.get("/Subtype") != "/Link":
                continue
            action = annotation.get("/A", {})
            dest = action.get("/D") if action.get("/S") == "/GoTo" else annotation.get("/Dest")
            if dest:
                assert dest in destinations
                actual[dest] += 1
    assert expected <= actual

    with (BATCH / "锚点.tsv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, delimiter="\t")
        writer.writerow(("标签", "批内PDF页标", "PDF目的地", "批内PDF物理页"))
        for label, data in names.items():
            writer.writerow((label, *data))
    return len(reader.pages), len(names), sum(expected.values()), len(table) - sum(expected.values())


def main():
    sources = check_pages()
    errata = read_table("勘误.tsv")
    for row in errata:
        evidence = re.findall(r"(?:evidence|original)/[^（）\s]+\.png", row["证据"])
        assert evidence and all((BATCH / path).is_file() for path in evidence), row["ID"]
    physical, anchors, links, pending = check_pdf(sources)
    assert (BATCH / "交接.md").is_file()
    print(f"已核 {len(sources)} 个源页、{len(errata)} 项勘误证据、{physical} 个成品页、{anchors} 个锚点、{links} 处跳转、{pending} 处待补。")


if __name__ == "__main__":
    main()
