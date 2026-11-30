import argparse
from collections import Counter
import csv
from pathlib import Path
import re

from pypdf import PdfReader

BATCH = Path(__file__).resolve().parent
ROOT = BATCH.parents[1]
AUX_PATTERN = re.compile(r"^\\newlabel\{([^}]+)\}\{\{(?:\{[^}]*\}|[^}])*\}\{([^}]+)\}\{[^}]*\}\{([^}]+)\}", re.M)
REFERENCE_PATTERN = re.compile(r"\\Book(?P<pending>Pending)?Link\{([^}]+)\}\{([^}]+)\}")
LABEL_PATTERN = re.compile(
    r"\\label\{([^}]+)\}|"
    r"\\Source(?:Page|Boundary)\{(\d+)\}\{\d+\}|"
    r"\\Book(?:New)?Example\*?\{([\d.]+)\}|"
    r"\\BookExercise(?:\[[^\]]*\])?\{([\d.]+)\}|"
    r"\\BookUnit\{([\d.]+)\}|"
    r"\\BookTag\{([^}]+)\}\{([^}]+)\}"
)
LATER = {
    "ex:2.1.10": "05｜§2.1 正文 PDF 124–134",
    "exercise:ex:6.3.11:1": "17｜§6.3 PDF 607–639",
    "sec:3.4": "08｜源书签 PDF 233",
    "sec:4.4": "11｜源书签 PDF 349",
    "sec:1.8": "04｜源书签 PDF 113",
    "exercise:1.8.5": "04｜§1.8 单元练习起于 PDF 123",
    "sec:1.4": "02｜源书签 PDF 64",
    "ex:4.1.5": "09｜§4.1 源书签起于 PDF 268，按节核对",
    "ex:4.5.28": "12｜§4.5 PDF 369–403",
    "ex:5.3.41": "15｜§5.3 PDF 499–533",
    "ex:1.3.17": "02｜§1.3 正文 PDF 42–60",
    "ex:5.1.37": "13｜§5.1 PDF 404–450",
}


def extract_targets(sources):
    labels = {}
    for page, source in sources.items():
        for match in LABEL_PATTERN.finditer(source):
            literal, source_page, example, exercise, unit, equation, tag = match.groups()
            label = literal or (
                f"source:{source_page}" if source_page else
                f"ex:{example}" if example else
                f"exercise:{exercise}" if exercise else
                f"unit:{unit}" if unit else f"eq:{equation}:{tag}"
            )
            if label in labels:
                raise ValueError(f"重复 LaTeX 锚点：{label}")
            labels[label] = page
    return labels


def check_pdf(pdf, aux):
    saved_labels = {name: (printed, dest) for name, printed, dest in AUX_PATTERN.findall(aux)}
    sources = {page: (BATCH / "pages" / f"P-{page:03d}.tex").read_text(encoding="utf-8-sig") for page in range(19, 42)}
    intended = extract_targets(sources)
    if set(intended) != set(saved_labels):
        raise ValueError(f"源码与 AUX 锚点不一致：{set(intended) ^ set(saved_labels)}")

    reader = PdfReader(pdf)
    destinations = reader.named_destinations
    physical = {}
    for name, (_, target) in saved_labels.items():
        if target not in destinations:
            raise ValueError(f"PDF 缺少目的地：{name} -> {target}")
        destination = destinations[target]
        number = reader.get_destination_page_number(destination) + 1
        if not 1 <= number <= len(reader.pages):
            raise ValueError(f"目的地不在输出范围：{name} -> {number}")
        physical[name] = number

    actual_links = Counter()
    for page in reader.pages:
        for ref in page.get("/Annots", []):
            annotation = ref.get_object()
            if annotation.get("/Subtype") != "/Link":
                continue
            action = annotation.get("/A", {})
            name = action.get("/D") if action.get("/S") == "/GoTo" else annotation.get("/Dest")
            if name:
                if name not in destinations:
                    raise ValueError(f"PDF 点击目标缺失：{name}")
                actual_links[name] += 1

    expected = Counter()
    rows = []
    for page, source in sources.items():
        for match in REFERENCE_PATTERN.finditer(source):
            pending, label, displayed = match.groups()
            kind, _, number = label.partition(":")
            if pending:
                later = LATER[label]
                rows.append((page, displayed, kind, number, label, later, "", "", "待后批按原图验证并改用 BookLink"))
            else:
                if label not in intended:
                    raise ValueError(f"无目标的正文引用：PDF {page} -> {label}")
                dest = saved_labels[label][1]
                expected[dest] += 1
                rows.append((page, displayed, kind, number, label, intended[label], physical[label], dest, "已核"))
    for dest, count in expected.items():
        allowance = 1 if dest.startswith("section.") else 0
        if not count <= actual_links[dest] <= count + allowance:
            raise ValueError(f"点击注释与正文引用数不一致：{dest}, {actual_links[dest]} vs {count}")

    with (BATCH / "引用.tsv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, delimiter="\t")
        writer.writerow(("发出PDF页", "链接字样", "目标类型", "目标编号", "标签", "目标源PDF页或定位依据", "目标批内PDF物理页", "PDF目的地", "状态"))
        writer.writerows(rows)

    with (BATCH / "锚点.tsv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, delimiter="\t")
        writer.writerow(("标签", "源PDF页", "原印页", "批内PDF物理页", "批内PDF页标", "PDF目的地"))
        for label, page in intended.items():
            printed, dest = saved_labels[label]
            writer.writerow((label, page, page - 18, physical[label], printed, dest))

    active_count = sum(expected.values())
    print(f"成品 {len(reader.pages)} 页，{len(intended)} 个源码锚点，{active_count} 处正文引用，{len(rows)-active_count} 处后批待补，{sum(actual_links.values())} 处 PDF 跳转注释。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", default="batch-01")
    args = parser.parse_args()
    check_pdf(ROOT / "build" / f"{args.job}.pdf", (ROOT / "build" / f"{args.job}.aux").read_text(encoding="utf-8"))

