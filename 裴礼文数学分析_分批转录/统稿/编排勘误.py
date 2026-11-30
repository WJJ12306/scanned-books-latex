"""Merge the batch errata records and typeset the accepted entries."""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORDS = ROOT / "统稿"
FIELDS = ("ID", "PDF页", "原印页", "位置", "原样", "更正或处理", "依据", "状态", "证据")
NON_ERRATA = {"原样保留", "原印已核", "识别校订", "读图校订，非原书数学勘误"}
CHAPTER_STARTS = (19, 124, 166, 268, 404, 566, 673)
CHAPTER_NAMES = "一二三四五六七"
EVIDENCE = re.compile(r"(?:evidence|source|original|review)[\\/][^（）\t\r\n]*?\.(?:png|jpe?g|pdf)\b", re.I)
ESCAPES = {
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "#": r"\#", "$": r"\$",
    "%": r"\%", "&": r"\&", "_": r"\_", "^": r"\textasciicircum{}",
    "~": r"\textasciitilde{}", "ᐟ": "⁄",
}
MATH_FONT_CHARS = set("↗↛⇒∀∃∇∈∘∣∬∮∼⊂⋯①②③𝐥𝑧")


def tex(text):
    tokens = []
    for chunk in re.split(r"(https?://[\w./?&=:-]+)", text):
        if chunk.startswith(("https://", "http://")):
            tokens.append(r"\url{" + chunk + "}")
        else:
            for char in chunk:
                if char in MATH_FONT_CHARS:
                    tokens.append(r"{\mdseries\BookErrataMath " + char + "}")
                else:
                    tokens.append(ESCAPES.get(char, char))
                if char in "+−=":
                    tokens.append(r"\allowbreak{}")
    return "".join(tokens)


def rows():
    for path in sorted(ROOT.glob("batches/*/勘误.tsv")):
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, delimiter="\t")
            assert tuple(reader.fieldnames) == FIELDS, path
            for row in reader:
                assert set(row) == set(FIELDS) and all(row.values()), (path, row)
                if row["状态"].startswith("source/") and path.parent.name == "08":
                    row["证据"], row["状态"] = row["状态"], "已改"
                matches = EVIDENCE.findall(row["证据"])
                assert matches, row
                for relative in matches:
                    assert (path.parent / relative).is_file(), (path, row, relative)
                row["证据"] = EVIDENCE.sub(
                    lambda m: f"batches/{path.parent.name}/" + m[0].replace("\\", "/"), row["证据"]
                )
                yield row


def save_tsv(path, items):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS, delimiter="\t")
        writer.writeheader()
        writer.writerows(items)


def entry(row):
    source = int(re.split(r"[-–—]", row["PDF页"])[0])
    fields = (row["ID"], f"source:{source:03d}", row["原印页"], row["位置"],
              row["原样"], row["更正或处理"], row["依据"])
    return r"\BookErratum" + "".join("{" + tex(field) + "}" for field in fields)


def main():
    records = list(rows())
    assert len({r["ID"] for r in records}) == len(records)
    records.sort(key=lambda r: int(re.split(r"[-–—]", r["PDF页"])[0]))
    accepted, pending = [], []
    for row in records:
        status = row["状态"]
        if status.startswith("已改") or status == "已说明":
            accepted.append(row)
        elif status.startswith("待核"):
            pending.append(row)
        else:
            assert status in NON_ERRATA, row
    save_tsv(RECORDS / "勘误复核.tsv", records)
    save_tsv(RECORDS / "待核事项.tsv", pending)

    with (ROOT / "frontmatter/errata.tex").open("w", encoding="utf-8", newline="\n") as file:
        print(r"""% 由「统稿/编排勘误.py」依据各批勘误表生成。
\clearpage
\begingroup
\newfontfamily\BookErrataMath{Cambria Math}
\def\BookErratum#1#2#3#4#5#6#7{%
  \par\addvspace{0.5\baselineskip}\Needspace{5\baselineskip}%
  \noindent\textbf{\BookLink{#2}{原印第 #3 页\enspace #4}}\quad{\small #1}\par\nobreak
  \noindent 原印\quad #5\par\nobreak
  \noindent 校订\quad #6\par\nobreak
  \noindent 依据\quad #7\par}
\raggedbottom
\setlength{\parindent}{0pt}
\setlength{\parskip}{0pt}
\markboth{勘误}{勘误}
\pdfbookmark[0]{勘误}{front-errata}
\BookFrontTitle{勘误}
所标页码为第三版扫描底本的正文章页。点击各条标题可跳往正文对应源页。
条目包括原书勘误和正文中已接入的补充说明。待核事项见本表末尾。\par
\small""", file=file)
        for chapter, low in enumerate(CHAPTER_STARTS, 1):
            high = (*CHAPTER_STARTS, 876)[chapter]
            name = f"第{CHAPTER_NAMES[chapter-1]}章"
            print(r"\Needspace{7\baselineskip}", file=file)
            print(rf"\pdfbookmark[1]{{{name}}}{{front-errata-{chapter}}}", file=file)
            print(rf"\BookHeading{{{name}}}", file=file)
            for row in accepted:
                if low <= int(re.split(r"[-–—]", row["PDF页"])[0]) < high:
                    print(entry(row), file=file)
        print(r"\Needspace{7\baselineskip}\pdfbookmark[1]{待核事项}{front-errata-pending}", file=file)
        print(r"\BookHeading{待核事项}", file=file)
        print("下列条目沿用目前可辨的原印或保守判读，留存相应依据。\\par", file=file)
        for row in pending:
            print(entry(row), file=file)
        print(r"\clearpage\endgroup", file=file)
    print(f"台账 {len(records)} 条，卷首勘误与补充说明 {len(accepted)} 条，待核 {len(pending)} 条。")


if __name__ == "__main__":
    main()
