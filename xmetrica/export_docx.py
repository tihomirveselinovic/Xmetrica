"""The report as a Word document (.docx) in APA 7 style, written directly as Office Open XML
(no extra library): numbered tables with real Word tables (editable), numbered figures, the
methods text and the interpretation.

Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
"""
from __future__ import annotations

import zipfile
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from . import APP_NAME, __version__
from .i18n import report_in, report_language, rt
from .results import _cells, data_line, text_columns

FONT = "Times New Roman"
BODY_PT = 12
TABLE_PT = 10
LANGUAGES = {"bs": "bs-Latn-BA"}      # for the spelling check of Word
EMU_PER_PX = 914400 / 96          # charts are sized in pixels at 96 dpi


def _x(s) -> str:
    return escape(str(s), {'"': "&quot;"})


def _run(text, bold=False, italic=False, size=None, color=None) -> str:
    props = ""
    if bold:
        props += "<w:b/>"
    if italic:
        props += "<w:i/>"
    if color:
        props += f'<w:color w:val="{color}"/>'
    if size:
        props += f'<w:sz w:val="{int(size * 2)}"/><w:szCs w:val="{int(size * 2)}"/>'
    rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
    return f'<w:r>{rpr}<w:t xml:space="preserve">{_x(text)}</w:t></w:r>'


def _p(runs, style=None, align=None, keep_next=False, space_after=None, indent_first=False) -> str:
    ppr = ""
    if style:
        ppr += f'<w:pStyle w:val="{style}"/>'
    if keep_next:
        ppr += "<w:keepNext/>"
    if space_after is not None:
        ppr += f'<w:spacing w:after="{space_after}"/>'
    if indent_first:
        ppr += '<w:ind w:firstLine="720"/>'
    if align:
        ppr += f'<w:jc w:val="{align}"/>'
    if not runs.startswith("<w:r"):
        runs = _run(runs)                  # plain text
    return f"<w:p>{'<w:pPr>' + ppr + '</w:pPr>' if ppr else ''}{runs}</w:p>"


TEXT_WIDTH = 9026                  # twips between the margins of an A4 page with 1 inch margins


def _table(tab: dict) -> str:
    head, body = _cells(tab)
    ncol = len(head)
    size = TABLE_PT if ncol <= 7 else TABLE_PT - 1
    # column widths in proportion to their longest content (headers may wrap between words)
    need = []
    for i, h in enumerate(head):
        cells = [len(r[i]) for r in body] or [0]
        word = max(len(w) for w in h.split()) if h.strip() else 1
        need.append(max(max(cells) + 2, word + 3))
    if ncol > 1:
        need[0] = min(need[0], int(sum(need) * 0.45))   # a long name column wraps rather than squeeze the numbers
    total = sum(need)
    widths = [int(TEXT_WIDTH * n / total) for n in need]

    words = text_columns(tab)

    def cell(text, first, header, last_row, width):
        borders = ""
        if header:
            borders = '<w:top w:val="single" w:sz="8" w:color="000000"/><w:bottom w:val="single" w:sz="8" w:color="000000"/>'
        elif last_row:
            borders = '<w:bottom w:val="single" w:sz="8" w:color="000000"/>'
        tcpr = f'<w:tcPr><w:tcW w:w="{width}" w:type="dxa"/><w:tcBorders>{borders}</w:tcBorders></w:tcPr>'
        align = "left" if first else "center"
        run = _run(text, size=size)
        return (f'<w:tc>{tcpr}<w:p><w:pPr><w:spacing w:before="20" w:after="20" w:line="240" w:lineRule="auto"/>'
                f'<w:jc w:val="{align}"/></w:pPr>{run}</w:p></w:tc>')
    rows = ['<w:tr><w:trPr><w:tblHeader/></w:trPr>' + "".join(cell(h, words[i], True, False, widths[i]) for i, h in enumerate(head))
            + "</w:tr>"]
    for j, r in enumerate(body):
        rows.append("<w:tr><w:trPr><w:cantSplit/></w:trPr>" + "".join(cell(c, words[i], False, j == len(body) - 1, widths[i])
                                                                    for i, c in enumerate(r)) + "</w:tr>")
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
    return (f'<w:tbl><w:tblPr><w:tblW w:w="{TEXT_WIDTH}" w:type="dxa"/><w:tblLayout w:type="fixed"/>'
            '<w:tblCellMar><w:left w:w="80" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar>'
            f'</w:tblPr><w:tblGrid>{grid}</w:tblGrid>' + "".join(rows) + "</w:tbl>")


def _image(rid: str, n: int, width_px: int, height_px: int, title: str) -> str:
    cx, cy = int(width_px * EMU_PER_PX), int(height_px * EMU_PER_PX)
    return (f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
            f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{n}" name="Figure {n}" descr="{_x(title)}"/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:nvPicPr><pic:cNvPr id="{n}" name="figure{n}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
            "</wp:inline></w:drawing></w:r>")


def build_docx(path: str, title: str, items: list, data_text: str = "", png=None) -> dict:
    """items: [(result, charts)] with charts = [Chart] (may be empty). png(chart) -> PNG bytes or None
    (without it no figures are written). Returns counts of tables and figures."""
    body = [_p(_run(title or rt("Results"), bold=True, size=14), align="center", space_after=240)]
    if data_text:
        body.append(_p(_run(data_text, italic=True, size=10), align="center", space_after=360))
    methods = [r.get("methods") for r, _ in items if r.get("methods")]
    if methods:
        body.append(_p(_run(rt("Statistical Analysis"), bold=True), keep_next=True))
        body.append(_p(" ".join(methods), indent_first=True))
    body.append(_p(_run(rt("Results"), bold=True), keep_next=True))
    media, tables, figures = [], 0, 0
    for result, charts in items:
        with report_in(result.get("language")):
            body.append(_p(_run(result["title"], bold=True, italic=True), keep_next=True))
            for s in result.get("interpretation", []):
                body.append(_p(s, indent_first=True))
            for tab in result["tables"]:
                if not tab["rows"]:
                    continue
                tables += 1
                body.append(_p(_run(rt("Table {n}", n=tables), bold=True), keep_next=True, space_after=0))
                body.append(_p(_run(tab["title"], italic=True), keep_next=True))
                body.append(_table(tab))
                notes = list(tab.get("footnotes", []))
                if notes:
                    body.append(_p(_run(rt("Note.") + " ", italic=True, size=TABLE_PT) + _run(" ".join(notes), size=TABLE_PT),
                                   space_after=240))
                else:
                    body.append(_p("", space_after=120))
            for c in charts if png else []:
                data = png(c)
                if not data:
                    continue
                figures += 1
                rid = f"rIdImg{figures}"
                media.append((rid, f"media/figure{figures}.png", data))
                body.append(_p(_run(rt("Figure {n}", n=figures), bold=True), keep_next=True, space_after=0))
                body.append(_p(_run(c.title, italic=True), keep_next=True))
                body.append(_p(_image(rid, figures, c.width, c.height, c.title), keep_next=True))
            extra = list(result.get("warnings", [])) + list(result.get("notes", []))
            ver = result.get("verification")
            if ver:
                extra.append(ver["text"])
            eng = result.get("engine", {})
            if eng:
                extra.append(rt("Computed with {engine}", engine=eng.get("label", eng.get("name", ""))) + ".")
            if result.get("data"):
                extra.append(rt("Data: {data}.", data=data_line(result["data"])))
            for s in extra:
                body.append(_p(_run(s, size=9, color="555555"), space_after=60))
            body.append(_p("", space_after=240))
    sect = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/>'
            "</w:sectPr>")
    document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                f"<w:body>{''.join(body)}{sect}</w:body></w:document>")
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
              f'<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}" '
              f'w:eastAsia="{FONT}"/><w:sz w:val="{BODY_PT * 2}"/><w:szCs w:val="{BODY_PT * 2}"/>'
              f'<w:lang w:val="{LANGUAGES.get(report_language(), "en-US")}"/></w:rPr></w:rPrDefault>'
              '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="360" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
              "</w:docDefaults>"
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
              '<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/>'
              '<w:tblPr><w:tblCellMar><w:left w:w="108" w:type="dxa"/><w:right w:w="108" w:type="dxa"/>'
              "</w:tblCellMar></w:tblPr></w:style></w:styles>")
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            'Target="styles.xml"/>'
            + "".join(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                      f'relationships/image" Target="{target}"/>' for rid, target, _ in media)
            + "</Relationships>")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f"<dc:title>{_x(title)}</dc:title><dc:creator>{APP_NAME} {__version__}</dc:creator>"
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created></cp:coreProperties>')
    app = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
           f"<Application>{APP_NAME} {__version__}</Application></Properties>")
    types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Default Extension="png" ContentType="image/png"/>'
             '<Override PartName="/word/document.xml" '
             'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
             '<Override PartName="/word/styles.xml" '
             'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
             '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
             '<Override PartName="/docProps/app.xml" '
             'ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/></Types>')
    root_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                 'officeDocument" Target="word/document.xml"/>'
                 '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/'
                 'core-properties" Target="docProps/core.xml"/>'
                 '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                 'extended-properties" Target="docProps/app.xml"/></Relationships>')
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("docProps/core.xml", core)
        z.writestr("docProps/app.xml", app)
        z.writestr("word/document.xml", document)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/_rels/document.xml.rels", rels)
        for _rid, target, data in media:
            z.writestr("word/" + target, data)
    import os
    os.replace(tmp, path)
    return {"tables": tables, "figures": figures}
