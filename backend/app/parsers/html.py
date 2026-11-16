import re
import json
from copy import deepcopy

from lxml import html

from .base import Fragment, ParseResult


def parse_html(data: bytes) -> ParseResult:
    # Explicit decoding prevents lxml's Latin-1 fallback on missing meta charset.
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = data.decode("utf-8", "replace")
    root = html.fromstring(text)
    for node in root.xpath('//script|//style|//nav|//footer|//noscript'):
        node.drop_tree()
    result = ParseResult()
    tree = root.getroottree()
    prose_xpath='//title|//h1|//h2|//h3|//p[not(ancestor::table[not(.//table)])]'
    for node in root.xpath(prose_xpath):
        value = re.sub(r"\s+", " ", "".join(node.itertext())).strip()
        if value:
            result.fragments.append(Fragment(value, dom_path=tree.getpath(node)))
    # Layout tables may contain all result tables. Emit each leaf table once,
    # rather than repeating its contents in giant parent rows.
    for ti, table in enumerate(root.xpath('//table[not(.//table)]')):
        preceding = table.xpath('preceding::*[self::p or self::h1 or self::h2 or self::h3 or self::b or self::strong][not(ancestor::table[not(.//table)])]')
        context = [re.sub(r'\s+', ' ', ''.join(n.itertext())).strip() for n in preceding]
        section = ''
        for line in context:
            if len(line) < 150 and (re.match(r'^[一二三四五六七八九十]+[、.．]', line)
                    or re.search(r'^主要.*(?:标的信息|成交标的)', line)):
                section = line
        spans = {}; headers = []; header_row = None
        for ri, row in enumerate(table.xpath('.//tr')):
            cells = []; col = 0
            for cell in row.xpath('./th|./td'):
                while (ri, col) in spans:
                    cells.append(spans[(ri, col)]); col += 1
                value = re.sub(r"\s+", " ", "".join(cell.itertext())).strip()
                try:
                    rowspan = min(200, max(1, int(cell.get("rowspan", 1))))
                    colspan = min(100, max(1, int(cell.get("colspan", 1))))
                except ValueError:
                    rowspan = colspan = 1
                for dc in range(colspan):
                    cells.append(value)
                    for dr in range(1, rowspan): spans[(ri + dr, col + dc)] = value
                col += colspan
            while (ri, col) in spans:
                cells.append(spans[(ri, col)]); col += 1
            if any(cells):
                if not headers:
                    headers = cells; header_row = ri
                result.fragments.append(Fragment(" | ".join(cells), dom_path=tree.getpath(row), table_no=ti, row_no=ri,
                    bbox_json=json.dumps({'html_table':True,'cells':cells,'headers':headers,
                        'header_row':header_row,'section':section,'context':context[-6:]},ensure_ascii=False)))
    # Layout tables can contain prose beside nested result tables. Excluding all
    # paragraphs with a table ancestor silently lost those winners and amounts.
    # Also retain direct div/span text that no emitted paragraph/leaf table owns.
    remaining=deepcopy(root)
    represented=remaining.xpath(prose_xpath+'|//table[not(.//table)]')
    for node in represented:
        if node is remaining:remaining=None;break
        if node.getparent() is not None:node.drop_tree()
    if remaining is not None:
        value=re.sub(r'\s+',' ', ' '.join(remaining.itertext())).strip()
        for n in range(0,len(value),5800):
            result.fragments.append(Fragment(value[n:n+6000],dom_path=tree.getpath(root)+f'#remaining-text-{n//5800+1}'))
    return result
