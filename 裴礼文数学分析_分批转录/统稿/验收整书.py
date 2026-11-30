"""Check the combined PDF and record source-page and citation destinations."""
import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import 验收批次 as batch_audit

RECORDS = ROOT / "统稿"
CHEBYSHEV_SOURCE = {181: 2, 207: 2, 300: 1, 313: 1, 367: 1, 368: 1, 369: 1}
RENDER_OUTSIDE_PAGE_TOLERANCE = 1.0


def write_tsv(path, header, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter="\t")
        writer.writerow(header)
        writer.writerows(rows)


def load_sources(plan):
    files, page_records = {}, {}
    for batch in plan["batches"]:
        number, start, end = batch["batch"], batch["pdf_first"], batch["pdf_last"]
        folder = ROOT / "batches" / number
        for name in ("交接.md", "验收记录.md"):
            assert (folder / name).stat().st_size > 0
        rows = batch_audit.read_tsv(folder / "页表.tsv", ("PDF页", "原印页", "源码", "原图", "校订复查"))
        assert [int(r["PDF页"]) for r in rows] == list(range(start, end + 1)), number
        for row in rows:
            source = int(row["PDF页"])
            assert source not in page_records and row["校订复查"].startswith(("已", "完成")), row
            image = folder / row["原图"]
            assert image.stat().st_size > 0, row
            path = folder / row["源码"]
            if source < 10 or source > 18:
                assert path == folder / "pages" / f"P-{source:03d}.tex" and path.stat().st_size > 0, row
            if source > 18:
                assert row["原印页"] == str(source - 18), row
                files[source] = path
            else:
                if source >= 10:
                    assert (folder / "目录原印.txt").exists()
                    path = ROOT / "frontmatter/toc.tex"
            page_records[source] = (number, row["原印页"], path.relative_to(ROOT).as_posix(),
                                    image.relative_to(ROOT).as_posix(), row["校订复查"],
                                    row.get("实际起稿来源", ""))
    assert set(page_records) == set(range(1, 876))
    assert set(files) == set(range(19, 876))
    return files, page_records


def source_links(files):
    for source, path in sorted(files.items()):
        text = batch_audit.COMMENT.sub(r"\1", batch_audit.read_text(path))
        for match in re.finditer(r"\\Book(Pending)?Link\b\s*", text):
            target, end = batch_audit.tex_group(text, match.end())
            caption, _ = batch_audit.tex_group(text, end)
            yield source, target, caption, bool(match[1])


def check_link_objects(doc, names, body_start):
    annotations = defaultdict(lambda: defaultdict(list))
    errata = Counter()
    externals = Counter()
    for index, page in enumerate(doc):
        for link in page.get_links():
            rect = link["from"]
            assert page.rect.contains(rect) and not rect.is_empty, (index + 1, link)
            action = doc.xref_get_key(link["xref"], "A/S")[1]
            if action == "/GoTo":
                kind, dest = doc.xref_get_key(link["xref"], "A/D")
                assert kind == "string" and dest in names, (index + 1, link)
                landed = names[dest]
                assert link["page"] == landed["page"] and 0 <= link["page"] < len(doc), (index + 1, link)
                landed_page = doc[landed["page"]]
                x, y = landed["to"]
                assert 0 <= x <= landed_page.rect.width and 0 <= y <= landed_page.rect.height, (index + 1, link)
                if index >= body_start:
                    annotations[dest][index].append(rect)
                else:
                    errata[dest] += 1
            else:
                assert action == "/URI" and link.get("uri", "").startswith(("http://", "https://")), link
                externals[link["uri"]] += 1
    return annotations, errata, externals


def check_body_links(doc, files, anchors, names, labels, sources, annotations):
    result, failures = [], []
    grouped = defaultdict(list)
    for source, target, caption, pending in source_links(files):
        assert not pending, (source, target)
        grouped[source, target].append(caption)
    for (source, target), captions in sorted(grouped.items()):
        name = labels[target]
        dest = names[name]
        available = annotations[name]
        start = sources[source]["page"]
        stop = sources[source + 1]["page"] if source < 875 else len(doc) - 1
        for caption in captions:
            actual = next((i for i in range(start, stop+1) if available[i]), None)
            if actual is None:
                failures.append((source, target, caption, start + 1, stop + 1))
                continue
            available[actual].pop()
            landing_page = doc[dest["page"]]
            result.append( (source, caption, target, anchors[target], actual+1, name,
                            dest["page"]+1, landing_page.get_label(),
                            round(landing_page.rect.height - dest["to"][1], 2), "已核") )
    assert not failures, failures[:40]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, default=ROOT / "build/main.pdf")
    parser.add_argument("--scan", type=Path, help="扫描底本的路径。")
    args = parser.parse_args()
    pdf = args.pdf
    plan = json.loads(batch_audit.read_text(ROOT / "批次清单.json"))
    bundled_scan = ROOT / "底本/底本.pdf"
    scan_path = args.scan or (bundled_scan if bundled_scan.is_file() else Path(plan["source_pdf"]))
    with scan_path.open("rb") as scan_file:
        assert hashlib.file_digest(scan_file, "sha256").hexdigest().upper() == plan["source_sha256"]
    with pymupdf.open(scan_path) as scan:
        assert len(scan) == plan["pdf_page_count"]
    files, original = load_sources(plan)
    issues = []
    anchors, links = batch_audit.parse_sources(files, range(19, 876), ROOT, issues)
    labels = batch_audit.read_aux(batch_audit.read_text(pdf.with_suffix(".aux")), issues)
    log = batch_audit.read_text(pdf.with_suffix(".log"))
    issues += [m[0] for m in batch_audit.COMPILE_ISSUE.finditer(log)]
    assert not issues, issues[:30]

    with pymupdf.open(pdf) as doc:
        names = doc.resolve_names()
        assert len(doc) == int(re.search(r"Output written on .*?\((\d+) pages?[,.)]", log, re.S)[1])
        sources = {source: names[labels[f"source:{source:03d}"]] for source in range(1, 876)}
        chapters = sorted((key for key in anchors if re.fullmatch(r"ch:\d", key)))
        sections = sorted((key for key in anchors if re.fullmatch(r"sec:\d\.\d", key)))
        units = sorted((key for key in anchors if re.fullmatch(r"unit:\d\.\d", key)))
        assert (len(chapters), len(sections), len(units)) == (7, 36, 36)
        assert [s[4:] for s in sections] == [u[5:] for u in units]
        assert all(name in names for label in anchors for name in (labels[label],))
        body_start = names[labels["ch:1"]]["page"]
        toc_start = sources[10]["page"]
        assert body_start in (toc_start + 9, toc_start + 10)
        intentional_blank = set(range(toc_start + 9, body_start))
        for source in range(1, 875):
            assert sources[source]["page"] <= sources[source+1]["page"], source
        assert len({labels[f"source:{source:03d}"] for source in sources}) == 875
        assert all(doc[i].get_label() == str(i-body_start+1) for i in range(body_start, len(doc)))
        page_map = []
        for source, dest in sources.items():
            page = doc[dest["page"]]
            top = page.rect.height - dest["to"][1]
            assert 0 <= top <= page.rect.height, (source, dest)
            page_map.append((source, *original[source], dest["page"]+1, page.get_label(),
                             round(top, 2), labels[f"source:{source:03d}"]))

        outlines = doc.get_toc(simple=False)
        body_outline = [(item[0], item[2], item[3].get("nameddest"))
                        for item in outlines if item[2] >= body_start + 1]
        expected = sorted(chapters + sections, key=lambda key: (int(key.split(":")[1].split(".")[0]),
                          int(key.split(".")[-1]) if key.startswith("sec:") else 0))
        assert body_outline == [(1 if key.startswith("ch:") else 2, names[labels[key]]["page"]+1,
                                 labels[key]) for key in expected], body_outline

        layout = []
        for index, page in enumerate(doc):
            spans = [span for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]
                     for line in block.get("lines", ()) for span in line["spans"] if span["text"].strip()]
            assert bool(spans) == (index not in intentional_blank), (index+1, len(spans))
            safe = page.rect + (-RENDER_OUTSIDE_PAGE_TOLERANCE, -RENDER_OUTSIDE_PAGE_TOLERANCE,
                                RENDER_OUTSIDE_PAGE_TOLERANCE, RENDER_OUTSIDE_PAGE_TOLERANCE)
            for span in spans:
                assert safe.contains(pymupdf.Rect(span["bbox"])), (index+1, span)
            for img in page.get_image_info():
                assert safe.contains(pymupdf.Rect(img["bbox"])), (index+1, img)
            layout.append((index+1, page.get_label(), len(spans), len(page.get_image_info())))

        for source, count in CHEBYSHEV_SOURCE.items():
            text = "".join(doc[i].get_text() for i in range(sources[source]["page"], sources[source+1]["page"]+1))
            surname = batch_audit.CHEBYSHEV_SURNAME
            assert text.count(surname) >= count, (source, text.count(surname))
        body_text = "".join(doc[i].get_text() for i in range(body_start, len(doc)))
        assert body_text.count(batch_audit.CHEBYSHEV_SURNAME) == sum(CHEBYSHEV_SOURCE.values())
        assert not batch_audit.CHEBYSHEV_VARIANTS.search(body_text)

        annotations, front, externals = check_link_objects(doc, names, body_start)
        rows = check_body_links(doc, files, anchors, names, labels, sources, annotations)
        assert len(rows) == sum(links.values())
        errata = batch_audit.read_tsv(RECORDS / "勘误复核.tsv", ("PDF页", "状态"))
        errata_expected = Counter(int(re.split("[-–—]", row["PDF页"])[0]) for row in errata
                                  if row["状态"].startswith(("已改", "已说明", "待核")))
        for source, count in errata_expected.items():
            assert front[labels[f"source:{source:03d}"]] >= count, (source, count)
        print(f"{len(doc)} 页，正文 {len(doc)-body_start} 页，源页去向 {len(page_map)}，"
              f"正文引用 {len(rows)}，卷首勘误跳转 {sum(errata_expected.values())}，"
              f"书签 {len(outlines)}，外链注释 {sum(externals.values())}。")

        write_tsv(RECORDS / "源页去向.tsv",
                  ("源PDF页", "批次", "原印页", "排版源码", "原图", "批次对图登记", "实际起稿来源",
                   "成品物理页", "成品页签", "锚点距顶(pt)", "PDF目的地"), page_map)
        write_tsv(RECORDS / "正文引用核验.tsv",
                  ("发出源PDF页", "链接字样", "标签", "目标源PDF页", "发出成品物理页", "PDF目的地",
                   "目标成品物理页", "目标成品页签", "目标距顶(pt)", "状态"), rows)
        write_tsv(RECORDS / "成品分页核验.tsv", ("物理页", "页签", "有效文字段", "图像块"), layout)
        write_tsv(RECORDS / "书签核验.tsv", ("层级", "书签文字", "成品物理页", "PDF目的地"),
                  [(level,title,page,attrs.get("nameddest","")) for level,title,page,attrs in outlines])


if __name__ == "__main__":
    main()
