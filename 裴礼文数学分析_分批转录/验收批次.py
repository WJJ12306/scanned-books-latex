import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from 分组校订 import CHEBYSHEV_SURNAME, CHEBYSHEV_VARIANTS

ROOT = Path(__file__).resolve().parent
COMMENT = re.compile(r"(?m)((?<!\\)(?:\\\\)*)%[^\n]*")
COMMAND = re.compile(
    r"\\(SourcePage|SourceBoundary|BookLink|BookPendingLink|BookExample|BookNewExample"
    r"|BookExercise|BookUnit|BookTag|label|includegraphics)\b\*?\s*"
)
TEX_DELIMITER = re.compile(r"\\.|[{}\[\]]")
PAGE_RANGE = re.compile(r"(\d+)(?:\s*[-–—]\s*(\d+))?")
PAGE_MARKER = re.compile(r"(?m)^\{(\d+)\}-{48}[ \t]*$")
EVIDENCE = re.compile(r"(?:evidence|source|original)[\\/][^（）\t\r\n]*?\.(?:png|jpe?g|pdf)\b", re.I)
COMPILE_ISSUE = re.compile(
    r"(?im)^!.*|Overfull \\[hv]box.*|Missing character:.*|"
    r"^(?:LaTeX|Package \S+|Class \S+).*Warning:.*|"
    r"^.*(?:undefined references|multiply defined|duplicate destination|already used, duplicate ignored).*$"
)
ANCHOR_PREFIX = {
    "BookExample": "ex:", "BookNewExample": "ex:",
    "BookExercise": "exercise:", "BookUnit": "unit:",
}
LINKS = {"BookLink", "BookPendingLink"}


def read_text(path):
    return path.read_text(encoding="utf-8-sig")


def read_tsv(path, required):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter="\t")
        missing = sorted(set(required) - set(reader.fieldnames or ()))
        if missing:
            raise ValueError(f"{path.name} 缺少列：{', '.join(missing)}")
        rows = list(reader)
        for number, row in enumerate(rows, 2):
            if None in row or None in row.values():
                raise ValueError(f"{path.name} 第 {number} 行列数不符")
        return rows


def has_file(path):
    return path.is_file() and path.stat().st_size > 0


def tex_group(text, start, opening="{", closing="}"):
    while start < len(text) and text[start].isspace():
        start += 1
    if text[start:start + 1] != opening:
        raise ValueError(f"缺少 {opening} 参数，字符位置 {start + 1}")
    stack = [closing]
    for match in TEX_DELIMITER.finditer(text, start + 1):
        token = match[0]
        if token == stack[-1]:
            stack.pop()
            if not stack:
                end = match.start()
                return text[start + 1:end], end + 1
        elif token == "{":
            stack.append("}")
        elif token == "[" and stack[-1] == "]":
            stack.append("]")
    raise ValueError(f"参数未闭合，字符位置 {start + 1}")


def parse_sources(paths, required, batch, issues):
    anchors = {}
    links = Counter()
    for page, path in sorted(paths.items()):
        text = COMMENT.sub(r"\1", read_text(path))
        for variant in sorted(set(CHEBYSHEV_VARIANTS.findall(text))):
            issues.append(f"源 PDF {page} 的俄文姓名写作 {variant}，正文统一为 {CHEBYSHEV_SURNAME}")
        markers = []
        for match in COMMAND.finditer(text):
            command = match[1]
            start = match.end()
            try:
                if command in ("BookExercise", "includegraphics") and text[start:start + 1] == "[":
                    _, start = tex_group(text, start, "[", "]")
                value, end = tex_group(text, start)
                value = value.strip()
                if command.startswith("Source"):
                    printed, _ = tex_group(text, end)
                    markers.append((value, printed.strip()))
                    label = "source:" + value
                elif command in LINKS:
                    tex_group(text, end)
                    links[page, value, command == "BookPendingLink"] += 1
                    continue
                elif command == "includegraphics":
                    if page in required and not any(
                        has_file(folder / (value + ext))
                        for folder in (ROOT, batch, path.parent)
                        for ext in (("",) if Path(value).suffix else ("", ".pdf", ".png", ".jpg", ".jpeg", ".eps"))
                    ):
                        issues.append(f"源 PDF {page} 缺图：{value}")
                    continue
                elif command == "BookTag":
                    number, _ = tex_group(text, end)
                    label = f"eq:{value}:{number.strip()}"
                else:
                    label = ANCHOR_PREFIX.get(command, "") + value
                if label in anchors:
                    issues.append(f"源码标签重复：{label}（源 PDF {anchors[label]}、{page}）")
                else:
                    anchors[label] = page
            except ValueError as error:
                issues.append(f"源 PDF {page} 的 \\{command}：{error}")
        if page in required and markers != [(f"{page:03d}", str(page - 18))]:
            issues.append(f"源 PDF {page} 的源码页标异常：{markers}")
    return anchors, links


def check_pages(batch, expected, paths, issues, notes):
    table = read_tsv(batch / "页表.tsv", ("PDF页", "原印页", "源码", "逐页草稿", "原图", "校订复查", "实际起稿来源"))
    pages = Counter(int(row["PDF页"]) for row in table)
    if pages != Counter(expected):
        issues.append(f"页表覆盖异常：缺 {sorted(expected - pages.keys())}，多出或重复 "
                      f"{sorted(page for page in pages if page not in expected or pages[page] > 1)}")
    run_cache = {}
    legacy = []
    for row in table:
        page = int(row["PDF页"])
        if page not in expected:
            continue
        if int(row["原印页"]) != page - 18 or not re.fullmatch(r"已(?:逐字逐式)?对图", row["校订复查"]):
            issues.append(f"源 PDF {page} 的原印页号或对图登记异常")
        if not row["源码"] or (batch / row["源码"]).resolve() != paths.get(page):
            issues.append(f"源 PDF {page} 的页表源码路径与实际正文不一致")
        draft = batch / row["逐页草稿"]
        image = batch / row["原图"]
        for path, suffix in ((draft, ".md"), (image, ".png")):
            if path.name != f"P-{page:03d}{suffix}" or not has_file(path):
                issues.append(f"源 PDF {page} 的草稿或原图缺失或页号错配：{path}")
        provenance = row["实际起稿来源"]
        run_value = row.get("OCR运行记录")
        if batch.name == "01" and not run_value and provenance:
            legacy.append(page)
            continue
        if not provenance.startswith("本批 Marker 草稿") or not run_value:
            issues.append(f"源 PDF {page} 缺少本批 Marker 起稿与运行记录")
            continue
        record = (batch / run_value).resolve()
        try:
            if record not in run_cache:
                run = json.loads(read_text(record))
                raw = Path(run["raw_markdown"])
                local_raw = record.parent / raw.parent.name / raw.name
                raw = local_raw if has_file(local_raw) else record.parent / raw
                pieces = PAGE_MARKER.split(read_text(raw))
                scanned = [int(marker) + 1 for marker in pieces[1::2]]
                if scanned != run["pages"] or len(set(scanned)) != len(scanned) or pieces[0].strip():
                    raise ValueError("OCR 原始页标与运行记录不符")
                run_cache[record] = dict(zip(scanned, pieces[2::2], strict=True))
            original = run_cache[record].get(page, "").strip()
            if not original or not has_file(draft) or read_text(draft).strip() != original:
                issues.append(f"源 PDF {page} 的逐页草稿与登记的 OCR 原始页不一致")
        except (OSError, ValueError, KeyError, TypeError) as error:
            run_cache[record] = {}
            issues.append(f"源 PDF {page} 的 OCR 证据无法核验：{error}")
    if legacy:
        notes.append(f"第 01 批历史页表无逐页 OCR 运行记录，{len(legacy)} 页仅检查登记、草稿和原图")


def check_errata(batch, expected, issues):
    rows = read_tsv(batch / "勘误.tsv", ("ID", "PDF页", "原印页", "证据"))
    seen = set()
    for row in rows:
        key = row["ID"]
        source = PAGE_RANGE.fullmatch(row["PDF页"].strip())
        printed = PAGE_RANGE.fullmatch(row["原印页"].strip())
        if source and printed:
            first, last = int(source[1]), int(source[2] or source[1])
            print_first, print_last = int(printed[1]), int(printed[2] or printed[1])
            valid_pages = min(expected) <= first <= last <= max(expected) and (
                print_first, print_last
            ) == (first - 18, last - 18)
        else:
            valid_pages = False
        if not key or key in seen or not valid_pages:
            issues.append(f"勘误 {key or '（无编号）'} 的编号或源页异常")
        seen.add(key)
        paths = [name.strip() for name in EVIDENCE.findall(row["证据"])]
        if not paths or any(not has_file(batch / name) for name in paths):
            issues.append(f"勘误 {key} 缺少可读取的原图证据")
    return len(rows)


def check_reference_table(batch, expected, anchors, links, issues):
    table = read_tsv(batch / "引用.tsv", ("发出PDF页", "标签", "状态"))
    recorded = Counter()
    inbound = Counter()
    for row in table:
        page, target, status = int(row["发出PDF页"]), row["标签"], row["状态"]
        if page in expected:
            pending = "待" in status and "临时锚点" not in status and "占位" not in status
            recorded[page, target, pending] += 1
        elif "联编副本实测" in status and page < min(expected):
            inbound[page, target] += 1
        else:
            issues.append(f"引用表发出页不属于本批：源 PDF {page} → {target}")
        target_page = row.get("目标源PDF页") or row.get("目标源PDF页或定位依据", "")
        if target_page.isdecimal() and target in anchors and anchors[target] != int(target_page):
            issues.append(f"引用表目标源页不符：源 PDF {page} → {target}，登记 {target_page}，源码 {anchors[target]}")
    source = Counter({key: value for key, value in links.items() if key[0] in expected})
    for label, differences in (("源码引用未登记", source - recorded), ("引用表与源码不符", recorded - source)):
        for (page, target, pending), count in sorted(differences.items()):
            issues.append(f"{label}：源 PDF {page} → {target}（{'待补' if pending else '活动'}，{count} 处）")
    for (page, target), count in inbound.items():
        if count > links[page, target, True] + links[page, target, False]:
            issues.append(f"引用表的前批来链在正式源码中缺失：源 PDF {page} → {target}")
    active = Counter({(page, target): count for (page, target, pending), count in source.items() if not pending})
    return active + inbound, sum(count for (_, _, pending), count in source.items() if pending)


def read_aux(text, issues):
    labels = {}
    for match in re.finditer(r"(?m)^\\newlabel\{([^{}]+)\}\s*", text):
        label = match[1]
        row, _ = tex_group(text, match.end())
        _, position = tex_group(row, 0)
        _, position = tex_group(row, position)
        _, position = tex_group(row, position)
        destination, _ = tex_group(row, position)
        if label in labels:
            issues.append(f"编译标签重复：{label}")
        labels[label] = destination
    return labels


def check_pdf(pdf, expected, anchors, active, issues, notes):
    from pypdf import PdfReader

    labels = read_aux(read_text(pdf.with_suffix(".aux")), issues)
    log = read_text(pdf.with_suffix(".log"))
    issues.extend(f"编译日志：{match[0].strip()}" for match in COMPILE_ISSUE.finditer(log))
    reader = PdfReader(pdf)
    destinations = reader.named_destinations
    physical = {name: reader.get_destination_page_number(dest) for name, dest in destinations.items()}
    match = re.search(r"Output written on .*?\((\d+) pages?[,.)]", log, re.S)
    if not match or int(match[1]) != len(reader.pages):
        issues.append("编译日志未确认成功，或成品 PDF 页数与日志不符")
    source_positions = {}
    for label, name in labels.items():
        match = re.fullmatch(r"source:(\d{3})", label)
        if match and 0 <= physical.get(name, -1) < len(reader.pages):
            source_positions[int(match[1])] = physical[name]

    covered = sorted(source_positions)
    if not expected <= source_positions.keys():
        issues.append(f"成品缺少源页锚点：{sorted(expected - source_positions.keys())}")
    ranges = {}
    for index, page in enumerate(covered):
        start = source_positions[page]
        end = source_positions[covered[index + 1]] if index + 1 < len(covered) else len(reader.pages) - 1
        if end < start:
            issues.append(f"源 PDF {page} 与下一源页的成品锚点逆序")
        ranges[page] = (start, end)
    active_targets = {label for _, label in active}
    outside = sorted(label for label in active_targets if label in anchors and anchors[label] not in ranges)
    if outside:
        notes.append(f"当前试编未包含 {len(outside)} 个目标的源页，请在联编成品验证：{', '.join(outside)}")
    for label, page in anchors.items():
        if page not in expected and label not in active_targets:
            continue
        destination = physical.get(labels.get(label), -1)
        if not 0 <= destination < len(reader.pages):
            issues.append(f"源 PDF {page} 的标签无有效成品锚点：{label}")
        elif page in ranges:
            start, end = ranges[page]
            # A source boundary can be attached to a line or display that breaks across output pages.
            if not start - 1 <= destination <= end + 1:
                issues.append(f"源 PDF {page} 的成品锚点偏离源页：{label} → 物理页 {destination + 1}")

    annotations = defaultdict(Counter)
    for index, page in enumerate(reader.pages):
        for ref in page.get("/Annots", []):
            annotation = ref.get_object()
            if annotation.get("/Subtype") != "/Link":
                continue
            action = annotation.get("/A", {})
            destination = action.get("/D") if action.get("/S") == "/GoTo" else annotation.get("/Dest")
            if isinstance(destination, str):
                if not 0 <= physical.get(destination, -1) < len(reader.pages):
                    issues.append(f"成品物理页 {index + 1} 的内部跳转目的地无效：{destination}")
                annotations[destination][index] += 1

    checks = []
    for (page, label), count in active.items():
        name = labels.get(label)
        if page not in ranges or label not in anchors or not 0 <= physical.get(name, -1) < len(reader.pages):
            issues.append(f"无法核对活动引用：源 PDF {page} → {label}")
        else:
            start, end = ranges[page]
            checks.append((end, start, page, label, name, count))
    for end, start, page, label, name, count in sorted(checks):
        available = annotations[name]
        checked = 0
        for index in range(start, end + 1):
            use = min(count - checked, available[index])
            checked += use
            available[index] -= use
        if checked < count:
            issues.append(f"成品跳转不足或目的地不符：源 PDF {page} → {label}（应有 {count}，找到 {checked}）")
    return len(reader.pages)


def find_pdf(batch):
    batch_number = batch.name
    candidates = [
        batch / "preview" / f"joined-01-{batch_number}.pdf",
        batch / "preview" / "joined" / f"batch-01-{batch_number}.pdf",
        batch / "preview" / f"batch-{batch_number}.pdf",
        ROOT / "build" / f"batch-{batch_number}.pdf",
    ]
    return next((path for path in candidates if has_file(path)), None)


def main():
    parser = argparse.ArgumentParser(description="验收裴礼文正文批次的页表、来源、引用、编译日志和成品 PDF。")
    parser.add_argument("batch", help="正文批号 01–26")
    parser.add_argument("--pdf", type=Path, help="指定试编 PDF，使用其同名 .aux 与 .log")
    parser.add_argument("--all-issues", action="store_true", help="输出全部异常")
    args = parser.parse_args()
    manifest = json.loads(read_text(ROOT / "批次清单.json"))
    entry = next((row for row in manifest["batches"] if row["batch"] == args.batch and args.batch != "00"), None)
    if not entry:
        parser.error("请选择批次清单中的正文批号 01–26")
    batch = ROOT / "batches" / args.batch
    expected = set(range(entry["pdf_first"], entry["pdf_last"] + 1))
    actual = {int(path.stem[2:]): path.resolve() for path in (batch / "pages").glob("P-[0-9][0-9][0-9].tex")}
    issues, notes = [], []
    if actual.keys() != expected:
        issues.append(f"正文文件覆盖异常：缺 {sorted(expected - actual.keys())}，多出 {sorted(actual.keys() - expected)}")
    pdf = args.pdf or find_pdf(batch)
    try:
        sources = {
            int(path.stem[2:]): path.resolve()
            for path in ROOT.glob("batches/*/pages/P-[0-9][0-9][0-9].tex")
            if int(path.stem[2:]) <= max(expected)
        }
        sources.update(actual)
        anchors, links = parse_sources(sources, expected, batch, issues)
        check_pages(batch, expected, actual, issues, notes)
        errata = check_errata(batch, expected, issues)
        active, pending = check_reference_table(batch, expected, anchors, links, issues)
        physical = check_pdf(pdf.resolve(), expected, anchors, active, issues, notes) if pdf else 0
        if not pdf:
            issues.append("找不到试编 PDF，请先联编或用 --pdf 指定")
    except (ImportError, OSError, ValueError, KeyError, TypeError) as error:
        issues.append(f"核验无法继续：{error}")
    else:
        print(f"第 {args.batch} 批｜{len(actual)}/{len(expected)} 源页｜{errata} 条勘误记录｜"
              f"{sum(active.values())} 处活动引用、{pending} 处待补｜成品 {physical} 页")
    for note in notes:
        print(f"说明：{note}")
    limit = len(issues) if args.all_issues else 20
    for issue in issues[:limit]:
        print(f"异常：{issue}")
    if len(issues) > limit:
        print(f"另有 {len(issues) - limit} 项异常，使用 --all-issues 查看")
    print(f"验收{'未通过' if issues else '通过'}，{len(issues)} 项异常")
    return bool(issues)


if __name__ == "__main__":
    sys.exit(main())
