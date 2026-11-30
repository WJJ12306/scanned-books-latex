import argparse
import csv
import json
import os
import re
from pathlib import Path

PAGE_FIELDS = ("PDF页", "原印页", "源码", "逐页草稿", "OCR运行记录", "原图", "校订复查", "复查重点", "实际起稿来源")
MATH = re.compile(r"(?m)^(\$\$)(.*?)\$\$|(?<!\\)\$(?!\$)((?:\\.|[^$\n\\])*)\$", re.DOTALL)
BOLD = re.compile(r"\*\*([^*\n]+)\*\*")
SPECIAL = re.compile(r"(?<!\\)([&%#_{}])")
CHEBYSHEV_SURNAME = "Чебышев"
CHEBYSHEV_VARIANTS = re.compile(
    r"(?<![\u0400-\u052f])(?:Чебыщев|Чебь[ІI]щев|Чебышёв|Чебыше\u0308в)(?![\u0400-\u052f])"
)


def page_name(page, suffix):
    return f"P-{page:03d}.{suffix}"


def source_markers(page):
    return tuple(rf"\{name}{{{page:03d}}}{{{page - 18}}}" for name in ("SourcePage", "SourceBoundary"))


def prose_to_tex(text):
    return BOLD.sub(r"\\textbf{\1}", SPECIAL.sub(r"\\\1", text))


def latex_draft(text, page):
    chunks = [source_markers(page)[0] + "\n"]
    position = 0
    for match in MATH.finditer(text):
        chunks.append(prose_to_tex(text[position:match.start()]))
        if match[1]:
            chunks.append("\\[\n" + match[2].strip() + "\n\\]")
        else:
            chunks.append(match[0])
        position = match.end()
    chunks.append(prose_to_tex(text[position:]))
    return CHEBYSHEV_VARIANTS.sub(CHEBYSHEV_SURNAME, "".join(chunks))


def nonempty(path):
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"缺少文件或文件为空：{path}")
    return path


def read_page_table(path):
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        table = csv.DictReader(file, delimiter="\t")
        if tuple(table.fieldnames or ()) != PAGE_FIELDS:
            raise ValueError(f"页表列名不符：{path}")
        rows = {}
        for row in table:
            page = int(row["PDF页"])
            if page in rows:
                raise ValueError(f"页表重复：PDF {page}")
            rows[page] = row
        return rows


def save_page_table(path, rows):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=PAGE_FIELDS, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows[page] for page in sorted(rows))
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description="将同轮 Marker 草稿机械转成可编辑 TeX，并分组登记已对图的页面。")
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--markdown", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--next", type=int, nargs="+", metavar="页", default=[])
    parser.add_argument("--checked", type=Path, help="可选，已完成组的 JSON 对象，键为页号，值为逐页复查要点。")
    parser.add_argument("--check-only", action="store_true", help="只检查登记状态和已有文件，不返回草稿路径。")
    args = parser.parse_args()

    def paths(page):
        name = page_name(page, "tex")
        return (
            nonempty(args.markdown / page_name(page, "md")),
            nonempty(args.source / page_name(page, "png")),
            args.batch / "drafts" / name,
            args.batch / "pages" / name,
        )

    try:
        record = json.loads(nonempty(args.record).read_text(encoding="utf-8-sig"))
        nonempty(Path(record["raw_markdown"]))
        pages = record["pages"]
        table = args.batch / "页表.tsv"
        rows = read_page_table(table)
        checked = json.loads(nonempty(args.checked).read_text(encoding="utf-8-sig")) if args.checked else {}
        if not isinstance(checked, dict):
            raise ValueError("复查记录应为以 PDF 页号为键的 JSON 对象")
        checked = {int(page): note for page, note in checked.items()}
        if not (set(checked) | set(args.next)) <= set(pages):
            raise ValueError("存在不在本次 OCR 运行记录中的源页")
        if len(set(args.next)) != len(args.next):
            raise ValueError("下组页码重复")

        for page, note in checked.items():
            if not isinstance(note, str) or not note.strip():
                raise ValueError(f"缺少 PDF {page} 的复查要点")
            markdown, image, draft, final = paths(page)
            nonempty(draft)
            if not nonempty(final).read_text(encoding="utf-8-sig").startswith(source_markers(page)):
                raise ValueError(f"PDF {page} 的源码页标不符")
            rows[page] = dict(zip(PAGE_FIELDS, (
                page, page - 18, f"pages/{final.name}", os.path.relpath(markdown, args.batch),
                os.path.relpath(args.record, args.batch), os.path.relpath(image, args.batch),
                "已对图", note.strip(), "本批 Marker 草稿",
            ), strict=True))

        for page, row in rows.items():
            markdown = nonempty(args.batch / row["逐页草稿"])
            image = nonempty(args.batch / row["原图"])
            run = nonempty(args.batch / row["OCR运行记录"])
            final = args.batch / "pages" / page_name(page, "tex")
            if not nonempty(final).read_text(encoding="utf-8-sig").startswith(source_markers(page)):
                raise ValueError(f"PDF {page} 的源码页标不符")
            run_data = json.loads(run.read_text(encoding="utf-8-sig"))
            if page not in run_data["pages"] or markdown.name != page_name(page, "md") or image.name != page_name(page, "png"):
                raise ValueError(f"PDF {page} 的登记来源不符")
            nonempty(Path(run_data["raw_markdown"]))
            nonempty(args.batch / "drafts" / final.name)

        if args.next and not args.check_only:
            args.batch.joinpath("drafts").mkdir(parents=True, exist_ok=True)
            args.batch.joinpath("pages").mkdir(exist_ok=True)
            for page in args.next:
                markdown, image, draft, final = paths(page)
                draft.write_text(latex_draft(markdown.read_text(encoding="utf-8-sig"), page), encoding="utf-8")
                print(f"{page}\t{draft.resolve()}\t{image.resolve()}")
        if checked:
            save_page_table(table, rows)
        print(f"已登记 {len(rows)} 页（本轮 OCR 覆盖 {len(pages)} 页）")
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
