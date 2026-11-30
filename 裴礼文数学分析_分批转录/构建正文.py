import argparse
from pathlib import Path

from frontmatter.build_toc import build_toc

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="按源 PDF 页拼接 LaTeX 正文。")
    parser.add_argument("--through", type=int, default=875)
    parser.add_argument("--require-through", action="store_true", help="要求正文完整覆盖到 --through 指定的源页。")
    args = parser.parse_args()
    pages = sorted(
        (int(path.stem.removeprefix("P-")), path)
        for path in ROOT.glob("batches/*/pages/P-*.tex")
        if 19 <= int(path.stem.removeprefix("P-")) <= args.through
    )
    if not pages:
        parser.error("没有可编译的正文页")
    actual = [number for number, _ in pages]
    last = args.through if args.require_through else actual[-1]
    expected = list(range(19, last + 1))
    if actual != expected:
        missing = sorted(set(expected) - set(actual))
        repeated = sorted({a for a, b in zip(actual, actual[1:]) if a == b})
        parser.error(f"正文页码异常。缺页 {len(missing)} 个（前 10 个 {missing[:10]}），重复页 {repeated}。")
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    page_text = {number: path.read_text(encoding="utf-8-sig").rstrip("\n") + "\n" for number, path in pages}
    try:
        body = build_toc(ROOT, page_text, build / "toc.tex")
    except ValueError as error:
        parser.error(str(error))
    (build / "body.tex").write_text(body, encoding="utf-8")
    mode = r"\def\BookPartialBody{}" if actual[-1] < 875 else "% Full body."
    (build / "body-mode.tex").write_text(mode + "\n", encoding="utf-8")
    print(f"PDF {actual[0]}–{actual[-1]}，共 {len(pages)} 个源页。")


if __name__ == "__main__":
    main()
