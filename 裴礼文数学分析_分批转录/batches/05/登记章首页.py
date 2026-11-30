import importlib.util
import sys
from pathlib import Path

# 章命令先换页，源页锚点必须在它之后。保留工程分组校订的其他规则。
script = Path(__file__).resolve().parents[2] / "分组校订.py"
spec = importlib.util.spec_from_file_location("group_review", script)
review = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(review)
source_markers = review.source_markers


def chapter_source_markers(page):
    markers = source_markers(page)
    if page == 124:
        opening = r"\chapter{一元函数的连续性}\label{ch:2}" + "\n"
        return (*markers, opening + markers[0])
    return markers


review.source_markers = chapter_source_markers

if __name__ == "__main__":
    review.main()
