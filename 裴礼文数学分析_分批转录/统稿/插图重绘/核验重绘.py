"""Verify the 143 redraws in the compiled book and render review contact sheets."""
import argparse
import csv
import hashlib
import re
from collections import Counter, defaultdict
from pathlib import Path

import pymupdf as fitz
from PIL import Image, ImageDraw
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
RECORDS = Path(__file__).resolve().parent
FIGURE_LINK = re.compile(r"\\includegraphics(?:\[(.*?)\])?\{([^{}]+)\}", re.S)
AUX_LABEL = re.compile(r"\\newlabel\{([^{}]+)\}\{\{[^}]*\}\{([^}]+)\}\{[^}]*\}\{([^}]+)\}")
PAIRS = [("2.1.2","2.1.3"),("7.2.7","7.2.8"),("7.2.9","7.2.10"),
         ("7.2.15","7.2.16"),("7.2.17","7.2.18"),("7.4.9","7.4.10"),
         ("7.4.15","7.4.16"),("7.4.17","7.4.18")]


def table(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream,delimiter="\t"))


def emit(path, rows):
    with path.open("w",encoding="utf-8-sig",newline="") as stream:
        writer = csv.DictWriter(stream,fieldnames=list(rows[0]),delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


def digest(data):
    return hashlib.sha256(data).digest()


def compose(a,b):
    x,y,u,v,h,k = a
    X,Y,U,V,H,K = b
    return (x*X+u*Y,y*X+v*Y,x*U+u*V,y*U+v*V,x*H+u*K+h,y*H+v*K+k)


def placements(pdf,index):
    stack = []
    matrix = (1,0,0,1,0,0)
    for operands,op in pdf.pages[index].get_contents().operations:
        if op == b"q":
            stack.append(matrix)
        elif op == b"Q":
            matrix = stack.pop()
        elif op == b"cm":
            matrix = compose(matrix,tuple(map(float,operands)))
        elif op == b"Do":
            yield str(operands[0]).lstrip("/"),matrix


def find_caption(page, symbol, number):
    matching = []
    for block in page.get_text("dict",flags=fitz.TEXTFLAGS_TEXT)["blocks"]:
        for line in block.get("lines",[]):
            text = "".join(span["text"] for span in line["spans"])
            if re.fullmatch(re.escape(symbol+number)+r"(?:[（(].*)?", "".join(text.split())):
                matching.append(fitz.Rect(line["bbox"]))
    assert len(matching) == 1, (page.number+1,number,matching)
    return matching[0]


def contact_sheets(items, book, directory):
    directory.mkdir(parents=True,exist_ok=True)
    groups = defaultdict(list)
    for row,page,rectangle,caption in items:
        key = row["重绘批次"]
        groups[key].append((row["图件标识"],page,rectangle,caption))
    for batch,group in groups.items():
        for start in range(0,len(group),12):
            excerpt = group[start:start+12]
            sheet = Image.new("RGB",(1440,960),"#eeeeee")
            draw = ImageDraw.Draw(sheet)
            for i,(key,page,frame,caption) in enumerate(excerpt):
                clip = fitz.Rect(frame) if caption is None else frame | caption
                clip += (-7,-4,7,4)
                pm = book[page].get_pixmap(matrix=fitz.Matrix(2.4,2.4),clip=clip,alpha=False)
                im = Image.frombytes("RGB",(pm.width,pm.height),pm.samples)
                im.thumbnail((350,286))
                x,y=(i%4)*360,(i//4)*320
                sheet.paste(im,(x+(360-im.width)//2,y+25+(286-im.height)//2))
                draw.text((x+8,y+6),f"{key}  /  PDF {page+1}",fill="black")
            sheet.save(directory/f"{batch}-figures-{start//12+1}.png")

    figures03 = {page for row,page,_,_ in items if row["重绘批次"]=="03"}
    groups = {
        "03-pages": sorted(figures03),
        "front": [0,8,9,117,118,119,127,128],
        "seams": sorted({
            book.resolve_names()[dest]["page"]
            for dest in book.resolve_names()
            if dest in {"chapter."+str(i) for i in range(1,8)}
        } | {len(book)-1}),
    }
    for label,numbers in groups.items():
        for start in range(0,len(numbers),6):
            sheet = Image.new("RGB",(1440,1365),"#eeeeee")
            draw = ImageDraw.Draw(sheet)
            for i,index in enumerate(numbers[start:start+6]):
                pm = book[index].get_pixmap(matrix=fitz.Matrix(1.2,1.2),alpha=False)
                im = Image.frombytes("RGB",(pm.width,pm.height),pm.samples)
                im.thumbnail((468,650))
                x,y=(i%3)*480,(i//3)*682
                sheet.paste(im,(x+(480-im.width)//2,y+21))
                draw.text((x+7,y+4),f"PDF {index+1} / {book[index].get_label()}",fill="black")
            sheet.save(directory/f"{label}-{start//6+1}.png")


def audit(book, pdf, labels):
    names = book.resolve_names()
    begin = names[labels["ch:1"][1]]["page"]
    figure_rows = table(RECORDS/"图件清单.tsv")
    assert Counter(row["重绘批次"] for row in figure_rows) == {"01":48,"02":50,"03":45}
    assert len({row["图件标识"] for row in figure_rows}) == 143
    uses = defaultdict(list)
    links = Counter()
    for index,page in enumerate(book):
        for xref,name,level,_ in page.get_xobjects():
            if level == 0:
                uses[digest(book.xref_stream(xref))].append((index,name))
        for link in page.get_links():
            dest = link.get("nameddest")
            if dest:
                links[dest,link["page"]] += 1
        if index >= begin:
            assert not page.get_image_info(), (index+1,"正文出现位图")
    ledger, layout, index_by_number = [], [], {}
    all_targets = {row["目标矢量PDF"] for row in figure_rows}
    all_rasters = {row["现用裁图"] for row in figure_rows}
    expected_src = defaultdict(list)
    for row in figure_rows:
        expected_src[row["正文源码"]].append(row["目标矢量PDF"])
    actual_src = defaultdict(list)
    for src_path in sorted((ROOT/"batches").glob("*/pages/P-*.tex")):
        path = src_path.relative_to(ROOT).as_posix()
        for _,image in FIGURE_LINK.findall(src_path.read_text(encoding="utf-8-sig")):
            assert image not in all_rasters,(path,image)
            if image in all_targets:
                actual_src[path].append(image)
    assert dict(actual_src) == dict(expected_src), (dict(actual_src),dict(expected_src))
    details = defaultdict(dict)
    for num in ("01","02"):
        for row in table(RECORDS/f"{num}-逐图验收.tsv"):
            details[row["图件标识"]] = row
    for row in table(RECORDS/"03-逐图对照.tsv"):
        details[row["图件标识"]] = row
    compiled = {}
    for row in figure_rows:
        target = row["目标矢量PDF"]
        key = row["图件标识"]
        source = int(row["源PDF页"])
        tag = row["现有图号锚点"]
        src_no = names[labels[f"source:{source:03d}"][1]]["page"]
        following = names[labels[f"source:{source+1:03d}"][1]]["page"]
        tex = Path(target).with_suffix(".tex")
        assert (ROOT/tex).is_file() and (ROOT/row["原扫描整页"]).is_file()
        options = [(opt,filename) for opt,filename in FIGURE_LINK.findall(
            (ROOT/row["正文源码"]).read_text(encoding="utf-8-sig")) if filename == target]
        assert len(options)==1, (key,options)
        with fitz.open(ROOT/target) as single:
            assert len(single)==1
            vector = len(single[0].get_drawings())
            assert vector>0 and not single[0].get_images(full=True) and not single[0].get_image_info(),key
            match = uses[digest(single[0].read_contents())]
            assert len(match)==1, (key,match)
            width,height = single[0].rect.width,single[0].rect.height
        index,name = match[0]
        assert src_no <= index <= following+1, (key,src_no+1,index+1,following+1)
        page = book[index]
        if index not in compiled:
            compiled[index] = list(placements(pdf,index))
        (a,b,c,d,x,y), = [matrix for form,matrix in compiled[index] if form==name]
        assert abs(b)<1e-6 and abs(c)<1e-6 and a>0 and d>0,key
        frame=fitz.Rect(x,page.rect.height-y-d*height,x+a*width,page.rect.height-y)
        pno = int(page.get_label())
        lm,rm = (23,25) if pno%2 else (25,23)
        mm = 72/25.4
        safe=fitz.Rect(lm*mm-.8,23*mm-1,page.rect.width-rm*mm+.8,page.rect.height-14*mm+1)
        assert safe.contains(frame), (key,frame,safe,index+1)
        caption = None
        total = 0
        status = "通过"
        if tag:
            dest = labels[tag][1]
            landing = names[dest]
            assert landing["page"] == index,(key,landing["page"]+1,index+1)
            assert abs(page.rect.height-landing["to"][1]-frame.y0)<3.2,(key,landing,frame)
            caption = find_caption(page,"图",key[4:])
            assert abs((caption.x0+caption.x1-frame.x0-frame.x1)/2)<4,(key,frame,caption)
            assert -1<caption.y0-frame.y1<24,(key,frame,caption)
            total = sum(count for (item,_),count in links.items() if item==dest)
            assert links[dest,index] == total,(key,total,links[dest,index])
            index_by_number[key[4:]] = (index,frame,caption)
        else:
            tag = "ex:"+key.removeprefix("dep-")
            landing = names[labels[tag][1]]
            cue = "将依赖关系看成" if key.endswith("10") else "变量的依赖关系为"
            assert "".join(cue.split()) in "".join(page.get_text().split()),(key,index+1)
            total = ""
            status += "（行内依赖图）" if key.endswith("10") else "（引导语与图同页）"
        detail = details[key]
        ledger.append({
            "重绘批次":row["重绘批次"], "图件标识":key, "源PDF页":source,
            "原印页":row["原印页"], "原扫描整页":row["原扫描整页"],"原裁图":row["现用裁图"],
            "图源":tex.as_posix(),"矢量图":target,"正文接入":row["正文源码"],
            "实装选项":options[0][0],"图号或例题锚点":tag,
            "成品物理页（从1计）":index+1,"成品正文页码":pno,"源页落点PDF页":src_no+1,
            "图号或例题落点PDF页":landing["page"]+1,"实装宽mm":f"{frame.width/mm:.2f}",
            "实装高mm":f"{frame.height/mm:.2f}","矢量路径数":vector,"内嵌位图数":0,
            "指向图号的链接注释数":total,"对照依据与核验项":detail["对照依据与核验项"],
            "原印差异与处理":detail["原印差异与处理"],"状态":status,
        })
        layout.append((row,index,frame,caption))
    for left,right in PAIRS:
        pg_a,a,cap_a = index_by_number[left]
        pg_b,b,cap_b = index_by_number[right]
        assert pg_a==pg_b and abs(cap_a.y0-cap_b.y0)<.5 and a.x1<b.x0,(left,right,pg_a,pg_b,a,b)
    return ledger,layout


def audit_errata(book, labels):
    """Pair each printed erratum ID with the title's PDF link on the same line."""
    expected = dict(re.findall(r"\\BookErratum\{([^{}]+)\}\{source:(\d+)\}",
                               (ROOT/"frontmatter/errata.tex").read_text(encoding="utf-8-sig")))
    assert len(expected) == 1084
    names = book.resolve_names()
    start = names["front-errata.0"]["page"]
    stop = names[labels["source:010"][1]]["page"]
    verified = {}
    for index in range(start,stop):
        page = book[index]
        links = [link for link in page.get_links() if link.get("nameddest")]
        for block in page.get_text("dict",flags=fitz.TEXTFLAGS_TEXT)["blocks"]:
            for line in block.get("lines",[]):
                spans = line["spans"]
                if len(spans)>1 and all(abs(span["size"]-9.9626)<.08 for span in spans):
                    joined = "".join(span["text"] for span in spans)
                    if joined in expected:
                        spans = [{"text":joined,"bbox":line["bbox"],"size":spans[0]["size"]}]
                for span in spans:
                    key = span["text"].strip()
                    if key not in expected or abs(span["size"] - 9.9626) > .08:
                        continue
                    source = expected[key]
                    target = labels["source:"+source][1]
                    destination = names[target]
                    rect = fitz.Rect(span["bbox"])
                    preceding = [link for link in links
                                 if abs(link["from"].y0-rect.y0)<4 and link["from"].x1<=rect.x0+.8]
                    if not preceding:
                        continue
                    assert {link["nameddest"] for link in preceding} == {target}, (
                        key,index+1,source,target,preceding)
                    assert key not in verified,(key,index+1)
                    verified[key] = {
                        "勘误编号":key,"勘误物理页":index+1,"勘误页签":page.get_label(),
                        "正文源PDF页":source,"正文成品物理页":destination["page"]+1,
                        "正文成品页签":book[destination["page"]].get_label(),
                        "PDF目的地":target,"状态":"通过",
                    }
    assert set(verified) == set(expected),(len(verified),list(set(expected)-set(verified))[:15])
    return [verified[key] for key in expected]



def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, default=ROOT/"build/redraw-final.pdf")
    parser.add_argument("--render", type=Path, help="Write contact sheets to this directory.")
    args=parser.parse_args()
    text=args.pdf.with_suffix(".aux").read_text(encoding="utf-8")
    labels={k:(p,n) for k,p,n in AUX_LABEL.findall(text)}
    pdf=PdfReader(args.pdf)
    with fitz.open(args.pdf) as book:
        ledger,layout=audit(book,pdf,labels)
        errata = audit_errata(book,labels)
        emit(RECORDS/"整书核验/勘误跳转核验.tsv",errata)
        emit(RECORDS/"整书图件接入核验.tsv",ledger)
        rows03=[r for r in ledger if r["重绘批次"]=="03"]
        emit(RECORDS/"03-逐图验收.tsv",rows03)
        if args.render:
            contact_sheets(layout,book,args.render)
        print(f"{len(book)} pages, {len(ledger)} redraws (batch 03: {len(rows03)}); "
              f"{sum(int(r['指向图号的链接注释数'] or 0) for r in ledger)} figure link annotations.")


if __name__=="__main__":
    main()

