import argparse
import json
import re
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="按 Marker 页标保存逐页草稿。")
    parser.add_argument("record", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    record = json.loads(args.record.read_text(encoding="utf-8-sig"))
    raw = Path(record["raw_markdown"]).read_text(encoding="utf-8-sig")
    pieces = re.split(r"(?m)^\{(\d+)\}-{48}[ \t]*$", raw)
    actual = [int(marker) + 1 for marker in pieces[1::2]]
    if actual != record["pages"] or pieces[0].strip():
        parser.error(f"输出页标与记录不符：{actual}")
    args.output.mkdir(parents=True, exist_ok=True)
    for number, body in zip(actual, pieces[2::2], strict=True):
        if not body.strip():
            parser.error(f"空草稿：PDF {number}")
        (args.output / f"P-{number:03d}.md").write_text(body.strip() + "\n", encoding="utf-8")
    print(f"已拆分 {len(actual)} 页。")


if __name__ == "__main__":
    main()
