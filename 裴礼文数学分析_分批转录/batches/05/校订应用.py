import json
import re
from pathlib import Path
import sys

batch = Path(__file__).resolve().parent
group = sys.argv[1]
changes = json.loads((batch / "checked" / f"{group}-改稿.json").read_text(encoding="utf-8"))
final = {}
for page, pairs in changes.items():
    name = f"P-{page}.tex"
    value = (batch / "drafts" / name).read_text(encoding="utf-8")
    for old, new in pairs:
        if old not in value:
            raise ValueError(f"{name}: {old!r}")
        value = value.replace(old, new)
    value = re.sub(r"(?m)^(☆|★|\\\*\\\* |\\\* )?(2\.\d+\.\d+)\s+", lambda m: (
        r"\BookExercise" + {"☆": r"[{\ensuremath{\star}\,}]", "★": r"[{\ensuremath{\star}\,}]", r"\* ": r"[*\enspace]", r"\*\* ": r"[**\enspace]"}.get(m[1], "") + "{" + m[2] + "} "
    ), value)
    value = re.sub(r"(?m)^\\textbf\{(提示|再提示|另证|注|证|解|分析|要点|导读|评述)\}", r"\\BookLead{\1}", value)
    value = re.sub(r"(?m)^\d+\. (?=\d+\))", "", value)
    final[name] = value
for name, value in final.items():
    (batch / "pages" / name).write_text(value, encoding="utf-8")
