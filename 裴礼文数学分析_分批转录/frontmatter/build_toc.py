"""Build the transcription of the printed contents and attach its targets."""

import csv
import re
from collections import Counter
from pathlib import Path

HEADING = re.compile(
    r"^\s*\\(?:BookHeading|subsection\*?|subsubsection\*?|noindent\\textbf|textbf|paragraph\*?)\s*\{"
)
ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX")


def normal_title(text):
    for macro, symbol in {r"\varepsilon": "ε", r"\epsilon": "ε", r"\forall": "∀", r"\exists": "∃"}.items():
        text = text.replace(macro, symbol)
    text = re.sub(r"\\Book(?:Pending)?Link\{[^{}]*\}", "", text)
    text = re.sub(r"\\textsuperscript\{new\}", "", text)
    text = re.sub(r"\\[a-zA-Z]+|\\[,;! ]", "", text)
    text = re.sub(r"^[{}$※＊☆* ]*(?:[a-zA-Z][.．、]|[一二三四五六七八九十]+[、．.])", "", text)
    return "".join(char for char in text.casefold() if char.isalnum() or char in "∀∃")


def printed_title(text):
    return text.replace("☆", r"{\normalfont\BookCircled{☆}}").replace("※", r"{\normalfont\BookCircled{※}}")


def build_toc(root, pages, output, audit_path=None):
    """Return the full body with named targets and write the contents TeX."""
    original = root / "batches" / "00" / "目录原印.txt"
    if not original.is_file() or len(pages) != 857:
        output.write_text("\\tableofcontents\n", encoding="utf-8")
        return "".join(pages.values())

    body = {page: text.splitlines(keepends=True) for page, text in pages.items()}
    tex = []
    audit = []
    counts = Counter()
    toc_pages = []
    inline = []
    heading_targets = set()

    def flush_inline():
        if inline:
            tex.append(r"\BookTocInline{" + r"\enspace\allowbreak ".join(inline) + "}")
            inline.clear()

    for raw in original.read_text(encoding="utf-8-sig").splitlines():
        if raw.startswith("@"):
            flush_inline()
            source = int(raw[1:])
            toc_pages.append(source)
            tex.append(rf"\BookTocPage{{{source:03d}}}")
            continue

        level, printed, title, *override = raw.split("|")
        page = int(printed) + 18
        counts[level] += 1
        if level in ("C", "S", "U"):
            target, = override
            needle = rf"\BookUnit{{{target.removeprefix('unit:')}}}" if level == "U" else rf"\label{{{target}}}"
            matches = [(i, line) for i, line in enumerate(body[page]) if needle in line]
            kind = "正文标签"
        else:
            heading = override[0] if override else title
            key = normal_title(heading)
            matches = []
            for i, line in enumerate(body[page]):
                marker = HEADING.match(line)
                if marker:
                    head = re.split(r"\\(?:phantomsection|label)\b", line[marker.end():], maxsplit=1)[0]
                    if normal_title(head) == key:
                        matches.append((i, line))
            target = f"toc-detail-{len(audit) + 1:03d}"
            kind = "细目标题"
        if len(matches) != 1:
            raise ValueError(f"目录源页 {source}：原印 {printed}「{title}」在源 PDF 第 {page} 页找到 {len(matches)} 个标题。")
        i, line = matches[0]
        if kind == "细目标题":
            key = (page, i)
            if key in heading_targets:
                raise ValueError(f"源 PDF 第 {page} 页第 {i + 1} 行重复用作细目目标。")
            heading_targets.add(key)
            at = HEADING.match(line).end()
            body[page][i] = line[:at] + rf"\hypertarget{{{target}}}{{}}" + line[at:]
        audit.append((source, ROMAN[source - 10], level, printed, title, page, kind, target, i + 1, line.strip()))

        heading = printed_title(title)
        if level == "I":
            inline.append(rf"\BookTocItem{{{target}}}{{{heading}（{printed}）}}")
        else:
            flush_inline()
            tex.append(rf"\BookTocRow{{{level}}}{{{target}}}{{{heading}}}{{{printed}}}")

    flush_inline()
    if toc_pages != list(range(10, 19)) or any(counts[level] != expected for level, expected in (("C", 7), ("S", 36), ("U", 36))):
        raise ValueError(f"目录的源页或结构不完整。{toc_pages} {counts}")
    output.write_text("\n".join([r"\BookTocStart", *tex, r"\BookTocEnd", ""]), encoding="utf-8")
    if audit_path is not None:
        with Path(audit_path).open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file, delimiter="\t")
            writer.writerow(("目录源PDF页", "目录原印页", "层级", "原印目标页", "原目录文案", "正文源PDF页",
                             "目标类型", "目标", "正文源码行", "正文目标证据"))
            writer.writerows(audit)
    return "".join("".join(lines) for lines in body.values())
