import csv
import json
import re
from collections import Counter
from pathlib import Path

import pymupdf
from PIL import Image, ImageOps
from pypdf import PdfReader

batch = Path(__file__).resolve().parent
preview = batch / 'preview'
label_pattern = re.compile(
    r'\\label\{([^}]+)\}|'
    r'\\Source(?:Page|Boundary)\{(\d+)\}\{\d+\}|'
    r'\\Book(?:New)?Example\*?\{([\d.]+)\}|'
    r'\\BookExercise(?:\[[^\]]*\])?\{([\d.]+)\}|'
    r'\\BookUnit\{([\d.]+)\}|'
    r'\\BookTag\{([^}]+)\}\{([^}]+)\}'
)
aux_pattern = re.compile(
    r'^\\newlabel\{([^}]+)\}\{\{(?:\{[^}]*\}|[^}])*\}\{([^}]+)\}\{[^}]*\}\{([^}]+)\}',
    re.M,
)
link_pattern = re.compile(r'\\Book(Pending)?Link\{([^}]+)\}\{([^}]+)\}')


def read_table(name):
    with (batch / name).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream, delimiter='\t'))


def write_table(name, header, rows):
    with (batch / name).open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, delimiter='\t')
        writer.writerow(header)
        writer.writerows(rows)


def get_source_targets(sources):
    targets = {}
    for number, text in sources.items():
        for match in label_pattern.finditer(text):
            literal, page, example, exercise, unit, scope, tag = match.groups()
            label = literal or (
                f'source:{page}' if page else
                f'ex:{example}' if example else
                f'exercise:{exercise}' if exercise else
                f'unit:{unit}' if unit else
                f'eq:{scope}:{tag}'
            )
            if label in targets:
                raise ValueError(f'重复源码标签 {label}')
            targets[label] = number
    return targets


def verify():
    numbers = list(range(73, 96))
    pages = read_table('页表.tsv')
    assert [int(row['PDF页']) for row in pages] == numbers
    sources = {}
    for row in pages:
        number = int(row['PDF页'])
        assert int(row['原印页']) == number - 18
        assert row['校订复查'] == '已对图'
        assert row['实际起稿来源'] == '本批 Marker 草稿'
        assert (batch / row['逐页草稿']).read_text(encoding='utf-8-sig').strip()
        assert (batch / row['原图']).is_file()
        record = json.loads((batch / row['OCR运行记录']).read_text(encoding='utf-8-sig'))
        assert number in record['pages']
        sources[number] = (batch / row['源码']).read_text(encoding='utf-8-sig')
    targets = get_source_targets(sources)
    assert all(targets[f'source:{number:03d}'] == number for number in numbers)
    aux = (preview / 'batch-03.aux').read_text(encoding='utf-8')
    reader = PdfReader(preview / 'batch-03.pdf')
    destinations = reader.named_destinations
    anchors = {}
    for name, page, dest in aux_pattern.findall(aux):
        assert name not in anchors
        physical = reader.get_destination_page_number(destinations[dest]) + 1
        assert 1 <= physical <= len(reader.pages)
        anchors[name] = (physical, page, dest)
    assert set(targets) <= set(anchors)
    actual = Counter()
    for page in reader.pages:
        for ref in page.get('/Annots', []):
            annotation = ref.get_object()
            if annotation.get('/Subtype') != '/Link':
                continue
            action = annotation.get('/A', {})
            dest = action.get('/D') if action.get('/S') == '/GoTo' else annotation.get('/Dest')
            if dest:
                assert dest in destinations
                actual[dest] += 1
    pending = {row['标签']: row['定位依据'] for row in read_table('待补.tsv')}
    external = {row['标签']: int(row['源PDF页']) for row in read_table('前批.tsv')}
    seen_pending = set()
    expected = Counter()
    links = []
    for number, text in sources.items():
        for match in link_pattern.finditer(text):
            deferred, label, shown = match.groups()
            if deferred:
                links.append((number, shown, label, pending[label], '', '', '待联编'))
                seen_pending.add(label)
                continue
            physical, _, dest = anchors[label]
            expected[dest] += 1
            source_page = targets.get(label)
            status = '已核'
            if source_page is None:
                source_page = external[label]
                status = '前批目标；预览占位已核'
            links.append((number, shown, label, source_page, physical, dest, status))
    assert seen_pending == set(pending)
    for dest, count in expected.items():
        assert actual[dest] >= count, (dest, actual[dest], count)
    write_table('锚点.tsv', ('标签', '源PDF页', '原印页', '批内PDF物理页', '批内PDF页标', 'PDF目的地'),
                ((name, number, number - 18, *anchors[name]) for name, number in targets.items()))
    write_table('引用.tsv', ('发出PDF页', '链接字样', '标签', '目标源PDF页或定位依据', '目标批内PDF物理页', 'PDF目的地', '状态'), links)
    print(f'源页 {len(numbers)}，批内锚点 {len(targets)}，正文跳转 {sum(expected.values())}，待联编 {len(links)-sum(expected.values())}。')


def render():
    thumbs = []
    with pymupdf.open(preview / 'batch-03.pdf') as document:
        for index, page in enumerate(document, 1):
            words = page.get_text('words')
            assert words, f'空输出页 {index}'
            for word in words:
                assert page.rect.contains(pymupdf.Rect(word[:4])), (index, word)
            pixmap = page.get_pixmap(dpi=115, alpha=False)
            pixmap.save(preview / f'render-{index:02d}.png')
            thumb = Image.frombytes('RGB', (pixmap.width, pixmap.height), pixmap.samples)
            thumb.thumbnail((380, 535))
            thumbs.append(ImageOps.expand(thumb, border=1, fill='#bbb'))
    for start in range(0, len(thumbs), 6):
        sheet = Image.new('RGB', (1170, 1094), '#ddd')
        for index, thumb in enumerate(thumbs[start:start + 6]):
            sheet.paste(thumb, (5 + (index % 3) * 390, 5 + (index // 3) * 547))
        sheet.save(preview / f'contact-{start // 6 + 1:02d}.png')
    print(f'已渲染并检查 {len(thumbs)} 个输出页的文字边界。')


if __name__ == '__main__':
    verify()
    render()
