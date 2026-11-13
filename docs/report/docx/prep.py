"""Turn the LaTeX report into one pandoc-friendly body.tex (numbers from the real LaTeX build).

Run after `latexmk -pdf report.tex` so report.aux / report.bbl are current."""
import re, shutil, subprocess, sys
from pathlib import Path

R = Path(__file__).resolve().parent.parent
B = Path(sys.argv[1])
B.mkdir(parents=True, exist_ok=True)
(B / 'assets').mkdir(exist_ok=True); (B / 'diagrams').mkdir(exist_ok=True)

aux = (R / 'report.aux').read_text()
labels = dict(re.findall(r'\\newlabel\{([^}]+)\}\{\{([^}]*)\}', aux))
cites = dict(re.findall(r'\\bibcite\{([^}]+)\}\{(\d+)\}', aux))

for png in (R / 'assets').glob('*.png'):
    shutil.copy(png, B / 'assets' / png.name)
for pdf in (R / 'diagrams').glob('*.pdf'):
    subprocess.run(['pdftoppm', '-png', '-r', '220', '-singlefile', str(pdf), str(B / 'diagrams' / pdf.stem)], check=True)

def braced(s, i):
    """s[i] == '{': return (content, index after the closing brace)."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == '{': depth += 1
        elif s[j] == '}':
            depth -= 1
            if depth == 0: return s[i + 1:j], j + 1
    raise ValueError('unbalanced')

def number_captions(tex):
    out, i = [], 0
    while (k := tex.find('\\caption', i)) != -1:
        out.append(tex[i:k]); j = k + len('\\caption')
        if tex[j] == '[':                       # drop the short (list) caption
            j = tex.index(']', j) + 1
        text, j = braced(tex, j)
        m = re.match(r'\s*\\label\{([^}]+)\}', tex[j:])
        if m:
            key = m.group(1); kind = 'Figure' if key.startswith('fig') else 'Table'
            text = f'{kind} {labels[key]}: {text}'
            j += m.end()
        out.append('\\caption{' + text + '}'); i = j
    out.append(tex[i:]); return ''.join(out)

def prep(tex, chap):
    tex = re.sub(r'\\cite\{([^}]+)\}', lambda m: '[' + ', '.join(
        str(n) for n in sorted(int(cites[k.strip()]) for k in m.group(1).split(','))) + ']', tex)
    # longtable: keep the first header only (the repeat-on-new-page header becomes a duplicate row)
    tex = re.sub(r'\\endfirsthead.*?\\endhead', r'\\endhead', tex, flags=re.S)
    tex = re.sub(r'\\bottomrule\\endfoot', '', tex)
    tex = number_captions(tex)
    tex = re.sub(r'\\ref\{([^}]+)\}', lambda m: labels[m.group(1)], tex)
    tex = re.sub(r'\\begin\{(tabular|longtable)\}\{([^\n]*?)\}(?=\s*\n|\\caption)',
                 lambda m: '\\begin{%s}{%s}' % (m.group(1), m.group(2).replace('@{}', '').replace('L{', 'p{')), tex)
    tex = re.sub(r'(\\includegraphics\[[^\]]*\]\{[^}]+)\.pdf\}', r'\1.png}', tex)
    n = 0
    def eq(m):
        nonlocal n; n += 1
        return '\\[' + m.group(1).strip() + ' \\qquad (' + f'{chap}.{n}' + ')\\]'
    return re.sub(r'\\begin\{equation\}(.*?)\\end\{equation\}', eq, tex, flags=re.S)

chapters = sorted((R / 'chapters').glob('ch*.tex'))
body = [prep(p.read_text(), i + 1) for i, p in enumerate(chapters)]

# References: the IEEEtran .bbl as plain numbered paragraphs, in citation order.
bbl = (R / 'report.bbl').read_text()
items = re.findall(r'\\bibitem\{([^}]+)\}\s*(.*?)(?=\\bibitem|\\end\{thebibliography\})', bbl, flags=re.S)
refs = []
for key, txt in items:
    txt = re.sub(r'\\BIBentry(ALT|STD)interwordspacing', '', txt)
    txt = re.sub(r'\\newblock\s*', '', txt)
    refs.append(f'{{[}}{cites[key]}{{]}}~' + ' '.join(txt.split()) + '\n')

macros = re.findall(r'\\newcommand\{\\(?:ProjectTitle|Student[ABC]|Guide|GuideDesignation|ReportMonth|AcademicYear)\}\{.*\}',
                    (R / 'report.tex').read_text())
doc = ('\\documentclass{report}\n' + '\n'.join(macros) + '\n\\begin{document}\n' + '\n'.join(body)
       + '\n\\chapter*{REFERENCES}\n' + '\n'.join(refs) + '\\end{document}\n')
(B / 'body.tex').write_text(doc)
print('chapters', len(chapters), 'refs', len(refs), 'labels', len(labels))
