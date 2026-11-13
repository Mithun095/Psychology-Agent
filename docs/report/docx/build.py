"""Build the Word version of the project report: pandoc body + python-docx front matter and layout.

Usage (needs pypandoc_binary + python-docx, e.g. in a throwaway venv):
    cd docs/report && latexmk -pdf report.tex          # refreshes report.aux / report.bbl
    python docx/build.py <work dir> <out.docx>
"""
import copy, re, subprocess, sys
from pathlib import Path

import pypandoc
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor, Emu
from docx.text.run import Run

KIT = Path(__file__).resolve().parent
R = KIT.parent
B = Path(sys.argv[1]); OUT = Path(sys.argv[2])
PANDOC = pypandoc.get_pandoc_path()
FONT = 'Times New Roman'
TEXT_W = Cm(15.5)                      # A4 minus 3 cm + 2.5 cm margins
TEXT_W_TW = int(15.5 / 2.54 * 1440)   # twips
W = lambda tag: qn('w:' + tag)
J, C, L = WD_ALIGN_PARAGRAPH.JUSTIFY, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT

subprocess.run([sys.executable, str(KIT / 'prep.py'), str(B)], check=True)

# ---------------------------------------------------------------- reference styles
ref = B / 'ref.docx'
with open(ref, 'wb') as fh:
    subprocess.run([PANDOC, '--print-default-data-file', 'reference.docx'], check=True, stdout=fh)
rd = Document(str(ref))

def style(name, size=12, bold=None, italic=None, align=None, spacing=None, before=None, after=None):
    st = rd.styles[name]
    st.font.name = FONT; st.font.size = Pt(size); st.font.color.rgb = RGBColor(0, 0, 0)
    rpr = st.element.get_or_add_rPr(); rf = rpr.find(W('rFonts'))
    if rf is None: rf = OxmlElement('w:rFonts'); rpr.insert(0, rf)
    for a in ('ascii', 'hAnsi', 'eastAsia', 'cs'): rf.set(W(a), FONT)
    for a in ('asciiTheme', 'hAnsiTheme', 'eastAsiaTheme', 'cstheme'):
        rf.attrib.pop(W(a), None)
    if bold is not None: st.font.bold = bold
    if italic is not None: st.font.italic = italic
    pf = st.paragraph_format
    if align is not None: pf.alignment = align
    if spacing is not None: pf.line_spacing = spacing
    if before is not None: pf.space_before = Pt(before)
    if after is not None: pf.space_after = Pt(after)
    return st

style('Normal', 12, spacing=1.5, after=6)
style('Body Text', 12, align=J, spacing=1.5, before=0, after=6)
style('First Paragraph', 12, align=J, spacing=1.5, before=0, after=6)
style('Compact', 12, align=J, spacing=1.5, before=0, after=2)
style('Heading 1', 16, bold=True, align=C, spacing=1.15, before=0, after=24).paragraph_format.page_break_before = True
style('Heading 2', 14, bold=True, spacing=1.15, before=18, after=8)
style('Heading 3', 12, bold=True, spacing=1.15, before=12, after=6)
style('Image Caption', 10.5, italic=False, align=C, spacing=1.15, before=4, after=12)
style('Table Caption', 10.5, italic=False, align=C, spacing=1.15, before=12, after=4)
style('Captioned Figure', 12, align=C, spacing=1.0, before=6, after=0)
for name in ('Heading 1', 'Heading 2', 'Heading 3', 'Table Caption'):
    rd.styles[name].paragraph_format.keep_with_next = True
rd.save(str(ref))

# ---------------------------------------------------------------- body via pandoc
body = B / 'body.docx'
subprocess.run([PANDOC, str(B / 'body.tex'), '-o', str(body), '--reference-doc', str(ref),
                '--number-sections', '--resource-path', str(B)], check=True, cwd=B)
doc = Document(str(body))

sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.left_margin, sec.right_margin, sec.top_margin, sec.bottom_margin = Cm(3), Cm(2.5), Cm(2.5), Cm(2.5)
sec.header_distance, sec.footer_distance, sec.gutter = Cm(1.25), Cm(1.25), Cm(0)

def field(par, instr, placeholder=''):
    def fc(kind):
        r = par.add_run(); e = OxmlElement('w:fldChar'); e.set(W('fldCharType'), kind); r._r.append(e)
    fc('begin')
    r = par.add_run(); it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = f' {instr} '; r._r.append(it)
    fc('separate'); par.add_run(placeholder); fc('end')

fp = sec.footer.paragraphs[0]; fp.alignment = C; field(fp, 'PAGE', '1')
pg = sec._sectPr.find(W('pgNumType'))
if pg is None: pg = OxmlElement('w:pgNumType'); sec._sectPr.append(pg)
pg.set(W('fmt'), 'decimal'); pg.set(W('start'), '1')

def style_id(p):
    ps = p._p.pPr.find(W('pStyle')) if p._p.pPr is not None else None
    return ps.get(W('val')) if ps is not None else ''

# Chapter headings: "1 Introduction" -> "CHAPTER 1" / "INTRODUCTION".
for p in doc.paragraphs:
    if style_id(p) == 'Heading1':
        text = p.text
        for r in list(p.runs): r._r.getparent().remove(r._r)
        m = re.match(r'\s*(\d+)\s+(.*)', text)
        if m:
            r = p.add_run(f'CHAPTER {m.group(1)}'); r.add_break(); p.add_run(m.group(2).upper())
        else:
            p.add_run(text.upper())

# Captions: bold "Figure 4.1:" / "Table 2.1:" prefix.
for p in doc.paragraphs:
    if style_id(p) in ('ImageCaption', 'TableCaption') and p.runs:
        r0 = p.runs[0]; m = re.match(r'((?:Figure|Table) [\d.]+:)(.*)', r0.text, flags=re.S)
        if m:
            r0.text = m.group(2)
            nr = copy.deepcopy(r0._r); r0._r.addprevious(nr)
            pre = Run(nr, p); pre.text = m.group(1); pre.bold = True

# References: hanging indent, tighter spacing.
after_refs = False
for p in doc.paragraphs:
    if style_id(p) == 'Heading1' and 'REFERENCES' in p.text: after_refs = True; continue
    if after_refs and p.text.strip():
        pf = p.paragraph_format; pf.left_indent = Cm(1.0); pf.first_line_indent = Cm(-1.0)
        pf.line_spacing = 1.15; pf.space_after = Pt(6); pf.alignment = L

# Images: never wider than the text block.
for ext in doc.element.body.iter(qn('wp:extent')):
    cx, cy = int(ext.get('cx')), int(ext.get('cy'))
    if cx > TEXT_W:
        k = TEXT_W / cx; nx, ny = str(int(cx * k)), str(int(cy * k))
        ext.set('cx', nx); ext.set('cy', ny)
        for a in ext.getparent().iter(qn('a:ext')): a.set('cx', nx); a.set('cy', ny)

# Tables: fixed widths that fit A4, horizontal rules, 10.5 pt text, bold header.
def border(parent, edge, sz, color='000000'):
    e = OxmlElement(f'w:{edge}'); e.set(W('val'), 'single'); e.set(W('sz'), str(sz)); e.set(W('space'), '0'); e.set(W('color'), color)
    parent.append(e)
for t in doc.tables:
    tbl = t._tbl; tblPr = tbl.tblPr
    gcols = tbl.tblGrid.findall(W('gridCol'))
    grid = [int(g.get(W('w'))) for g in gcols]; tot = sum(grid) or 1
    cols = [int(g * TEXT_W_TW / tot) for g in grid]
    for g, w in zip(gcols, cols): g.set(W('w'), str(w))
    tw = tblPr.find(W('tblW'))
    if tw is None: tw = OxmlElement('w:tblW'); tblPr.append(tw)
    tw.set(W('type'), 'dxa'); tw.set(W('w'), str(sum(cols)))
    for tag in ('tblBorders', 'tblLayout'):
        old = tblPr.find(W(tag))
        if old is not None: tblPr.remove(old)
    b = OxmlElement('w:tblBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'): border(b, edge, 6)   # full grid, as in the department sample
    lay = OxmlElement('w:tblLayout'); lay.set(W('type'), 'fixed')
    later = next((e for e in tblPr if e.tag in {W(t) for t in ('shd', 'tblCellMar', 'tblLook', 'tblCaption', 'tblDescription')}), None)
    for el in (b, lay):                  # schema order: ... tblBorders, shd, tblLayout, tblCellMar, tblLook
        (later.addprevious(el) if later is not None else tblPr.append(el))
    for row in t.rows:
        for ci, cell in enumerate(row.cells):
            if ci < len(cols): cell.width = Emu(cols[ci] * 635)
            for par in cell.paragraphs:
                par.paragraph_format.line_spacing = 1.1; par.paragraph_format.space_after = Pt(2); par.paragraph_format.alignment = L
                for r in par.runs: r.font.size = Pt(10.5)
    for cell in t.rows[0].cells:
        tb = OxmlElement('w:tcBorders'); border(tb, 'bottom', 6); cell._tc.get_or_add_tcPr().append(tb)
        for par in cell.paragraphs:
            for r in par.runs: r.bold = True

# ---------------------------------------------------------------- front matter
front = []
def para(text='', size=12, bold=False, italic=False, align=C, after=6, before=0, spacing=1.15, style=None):
    p = doc.add_paragraph(style=style); front.append(p)
    pf = p.paragraph_format; pf.alignment = align; pf.space_after = Pt(after); pf.space_before = Pt(before); pf.line_spacing = spacing
    if text:
        r = p.add_run(text); r.font.size = Pt(size); r.bold = bold; r.italic = italic; r.font.name = FONT
    return p
def runs(p, parts):
    for text, bo, it in parts:
        r = p.add_run(text); r.bold = bo; r.italic = it; r.font.size = Pt(12); r.font.name = FONT
def page_break():
    para(after=0).add_run().add_break(WD_BREAK.PAGE)
def banner():
    para(after=6).add_run().add_picture(str(R / 'assets' / 'nitte_banner.png'), width=Cm(13.5))

mac = dict(re.findall(r'\\newcommand\{\\(\w+)\}\{(.*)\}', (R / 'report.tex').read_text()))
students = [mac['StudentA'], mac['StudentB'], mac['StudentC']]
title = mac['ProjectTitle']

# Cover
banner(); para(after=24)
para(f'\u201c{title}\u201d', 18, bold=True, after=60)
para('Project Report submitted by', 14, bold=True, italic=True, after=8)
for s in students: para(s, 14, bold=True, after=2)
para(after=30)
para('Under the Guidance of', 14, bold=True, italic=True, after=4)
para(mac['Guide'], 14, bold=True, after=0)
para(mac['GuideDesignation'], 13, after=30)
para('In partial fulfillment of the requirements for the award of', 13, italic=True, after=0)
para('Bachelor of Technology in Information Science and Engineering', 13, italic=True, after=60)
for line in ('Department of Information Science and Engineering', 'NMAM Institute of Technology, Nitte - 574110',
             '(Affiliated to NITTE (Deemed to be University), Mangalore)'):
    para(line, 12, after=0)
para(mac['ReportMonth'], 14, bold=True, before=18)
page_break()

# Certificate
banner()
# Department watermark behind the text, as on the sample certificate: grey N, 5 cm wide,
# centred behind the degree and certification lines.
wm_run = front[-1].add_run(); wm_run.add_picture(str(R / 'assets' / 'nitte_watermark_cert.png'), width=Cm(5))
inline = wm_run._r.find('.//' + qn('wp:inline'))
cx, cy = int(inline.find(qn('wp:extent')).get('cx')), int(inline.find(qn('wp:extent')).get('cy'))
anchor = OxmlElement('wp:anchor')
for k, v in dict(distT='0', distB='0', distL='0', distR='0', simplePos='0', relativeHeight='0', behindDoc='1',
                 locked='0', layoutInCell='1', allowOverlap='1').items(): anchor.set(k, v)
sp = OxmlElement('wp:simplePos'); sp.set('x', '0'); sp.set('y', '0'); anchor.append(sp)
ph = OxmlElement('wp:positionH'); ph.set('relativeFrom', 'page'); al = OxmlElement('wp:align'); al.text = 'center'; ph.append(al); anchor.append(ph)
pv = OxmlElement('wp:positionV'); pv.set('relativeFrom', 'page'); off = OxmlElement('wp:posOffset')
off.text = str(int(Cm(13.0)) - cy // 2); pv.append(off); anchor.append(pv)   # Word lays the page out tighter than LaTeX
for tag in ('wp:extent', 'wp:effectExtent'):
    el = inline.find(qn(tag))
    if el is not None: anchor.append(el)
anchor.append(OxmlElement('wp:wrapNone'))
for tag in ('wp:docPr', 'wp:cNvGraphicFramePr', 'a:graphic'):
    el = inline.find(qn(tag))
    if el is not None: anchor.append(el)
inline.getparent().replace(inline, anchor)
para('DEPARTMENT OF INFORMATION SCIENCE AND ENGINEERING', 13, bold=True, before=6, after=6)
para('CERTIFICATE', 20, after=10)
para('Certified that the project work entitled', 12, italic=True, after=4)
para(f'\u201c{title}\u201d', 12, bold=True, italic=True, after=4)
para('is a bonafide work carried out by', 12, italic=True, after=4)
for s in students: para(s, 12, bold=True, italic=True, after=0)
para('in partial fulfillment of the requirements for the award of', 12, italic=True, before=4, after=0)
runs(para(after=10), [('Bachelor of Technology Degree in Information Science and Engineering', True, True), (' prescribed by ', False, True),
                      ('NITTE (Deemed to be University), Mangalore', True, True), (f' during the year {mac["AcademicYear"]}.', False, True)])
para('It is certified that all corrections and suggestions indicated for Internal Assessment have been incorporated in the '
     'report deposited in the departmental library. The project report has been approved as it satisfies the academic '
     'requirements in respect of the project work prescribed for the Bachelor of Technology Degree.', 11, italic=True,
     align=J, after=48)

def sign_table(rows, widths, bold_first=True):
    t = doc.add_table(rows=len(rows), cols=len(widths)); front.append(t)
    for ri, row in enumerate(rows):
        for ci, txt in enumerate(row):
            c = t.cell(ri, ci); c.width = Cm(widths[ci]); p0 = c.paragraphs[0]; p0.alignment = C
            r = p0.add_run(txt); r.font.size = Pt(12); r.font.name = FONT
            r.bold = (bold_first and ri == 0) or txt.startswith('Signature'); r.italic = txt.startswith('Signature')
sign_table([['______________________'] * 3, ['Signature of the Guide', 'Signature of the HOD', 'Signature of the Principal']],
           [5.1, 5.1, 5.1], bold_first=False)
para('Semester End Viva Voce Examination', 12, bold=True, before=30, after=10)
sign_table([['Name of the Examiners', 'Signature with Date'], ['1. ______________________', '______________________'],
            ['', ''], ['2. ______________________', '______________________']], [7.7, 7.7])
page_break()

# Acknowledgement and abstract from their LaTeX sources
def tex_paras(path):
    s = Path(path).read_text()
    s = re.sub(r'\\(chapter\*|addcontentsline|FrontHeading|label)\{[^}]*\}(\{[^}]*\}\{[^}]*\})?', '', s)
    s = re.sub(r'\\(clearpage|phantomsection|par)\b', '', s)
    s = re.sub(r'\{\\setlength\{\\parindent\}\{[^}]*\}\\setlength\{\\parskip\}\{[^}]*\}', '', s).replace('\\textbf{\\Guide}', '**' + mac['Guide'] + '**')
    s = re.sub(r'\\textbf\{([^}]*)\}', r'**\1**', s).replace('}', '')
    for k in sorted(mac, key=len, reverse=True): s = s.replace('\\' + k, mac[k])   # \\GuideDesignation before \\Guide
    s = s.replace('``', '\u201c').replace("''", '\u201d').replace('~', ' ')
    return [' '.join(x.split()) for x in re.split(r'\n\s*\n', s) if x.strip()]
for head, path in (('ACKNOWLEDGEMENT', R / 'front' / 'acknowledgement.tex'), ('ABSTRACT', R / 'front' / 'abstract.tex')):
    h = para(style='Heading 1'); r = h.add_run(head); r.underline = True
    for t in tex_paras(path):              # justified, no indent, a blank line between paragraphs, **bold** names
        p = para(align=J, after=14 if head == 'ACKNOWLEDGEMENT' else 8, spacing=1.5 if head == 'ACKNOWLEDGEMENT' else 1.3)
        for k, part in enumerate(t.split('**')):
            if part: runs(p, [(part, k % 2 == 1, False)])

# Contents, figures, tables (Word fills these in when it updates fields on opening)
for head, instr in (('TABLE OF CONTENTS', 'TOC \\o "1-3" \\h \\z \\u'),
                    ('LIST OF FIGURES', 'TOC \\h \\z \\t "Image Caption,1"'),
                    ('LIST OF TABLES', 'TOC \\h \\z \\t "Table Caption,1"')):
    p = para(head, 16, bold=True, after=18); p.paragraph_format.page_break_before = True
    field(para(align=L), instr, 'Right-click here and choose Update Field to fill in this list.')

# End the front matter with its own section: lower-roman page numbers, none on the cover.
end = para(after=0)
fsect = copy.deepcopy(sec._sectPr)
fpg = fsect.find(W('pgNumType')); fpg.set(W('fmt'), 'lowerRoman'); fpg.set(W('start'), '1')
fsect.append(OxmlElement('w:titlePg'))
end._p.get_or_add_pPr().append(fsect)

bodyel = doc.element.body
for i, item in enumerate(front):            # move the front matter (built at the end) to the start
    el = item._p if hasattr(item, '_p') else item._tbl
    bodyel.remove(el); bodyel.insert(i, el)

# Pandoc OMML schema slips: m:nor and m:sty can't share an m:rPr; m:count precedes m:mcJc.
M = lambda tag: qn('m:' + tag)
for rpr in doc.element.body.iter(M('rPr')):
    if rpr.find(M('nor')) is not None:
        for sty in rpr.findall(M('sty')): rpr.remove(sty)
for mcpr in doc.element.body.iter(M('mcPr')):
    cnt = mcpr.find(M('count'))
    if cnt is not None: mcpr.remove(cnt); mcpr.insert(0, cnt)

# Bullets: pandoc's Symbol-font glyph shows as a box without that font (LibreOffice, Google Docs).
for lvl in doc.part.numbering_part.element.iter(W('lvl')):
    fmt = lvl.find(W('numFmt'))
    if fmt is not None and fmt.get(W('val')) == 'bullet':
        lvl.find(W('lvlText')).set(W('val'), '•')
        rpr = lvl.find(W('rPr'))
        if rpr is None: rpr = OxmlElement('w:rPr'); lvl.append(rpr)
        for rf in rpr.findall(W('rFonts')): rpr.remove(rf)
        rf = OxmlElement('w:rFonts')
        for a in ('ascii', 'hAnsi', 'cs'): rf.set(W(a), FONT)
        rpr.insert(0, rf)

upd = OxmlElement('w:updateFields'); upd.set(W('val'), 'true')
st = doc.settings.element            # schema order: updateFields comes before these
nxt = next((e for e in st if e.tag in {W(t) for t in ('hdrShapeDefaults', 'footnotePr', 'endnotePr', 'compat',
            'docVars', 'rsids')} or e.tag.endswith('}mathPr') or e.tag.endswith('}themeFontLang')), None)
(nxt.addprevious(upd) if nxt is not None else st.append(upd))
cp = doc.core_properties; cp.title = title; cp.author = 'V Mithun Mallya, Thushara Balakrishna, Vignesh N Salian'
doc.save(str(OUT))
print('saved', OUT)
