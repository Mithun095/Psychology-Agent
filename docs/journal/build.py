"""Build the journal article: PDF (pdflatex + bibtex) and DOCX (pandoc + citeproc, JMIR's own CSL style).

    python3 docs/journal/build.py [--python /path/to/python-with-pypandoc_binary]

Outputs docs/journal/build/journal.pdf and journal.docx. The DOCX gets PNG figures
(JMIR asks for PNG) rendered from the vector PDFs. On Windows run it with
%USERPROFILE%\\psych-paper-tools\\venv\\Scripts\\python.exe. Missing sections are stubbed with a
warning so a draft still builds.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "build"
SRC = OUT / "src"
TOOLS = Path.home() / "psych-paper-tools"  # tectonic + a venv with pypandoc_binary and pymupdf


def flatten(path: Path) -> str:
    """Inline \\input{...} recursively (pandoc's own \\input handling ignores the build copy)."""
    return re.sub(r"\\input\{([^}]+)\}", lambda m: flatten(SRC / (m.group(1).removesuffix(".tex") + ".tex")),
                  path.read_text(encoding="utf-8"))


def main() -> None:
    py = sys.argv[sys.argv.index("--python") + 1] if "--python" in sys.argv else sys.executable
    if SRC.exists():
        shutil.rmtree(SRC)
    shutil.copytree(HERE, SRC, ignore=shutil.ignore_patterns("build", "*.py", "*.md"))
    for m in re.finditer(r"\\input\{([^}]+)\}", "".join(p.read_text(encoding="utf-8") for p in SRC.rglob("*.tex"))):
        f = SRC / (m.group(1).removesuffix(".tex") + ".tex")
        if not f.exists():
            print(f"warning: {f.relative_to(SRC)} missing, stubbed")
            f.write_text("")

    # ---- PDF
    if shutil.which("latexmk"):
        cmd = ["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", "-quiet", "journal.tex"]
    else:  # Windows: the single-file tectonic engine (runs BibTeX itself)
        cmd = [os.environ.get("TECTONIC") or shutil.which("tectonic") or str(TOOLS / "tectonic" / "tectonic.exe"),
               "--keep-logs", "journal.tex"]
    subprocess.run(cmd, cwd=SRC, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    shutil.copy(SRC / "journal.pdf", OUT / "journal.pdf")

    # ---- DOCX: flatten, swap PDF figures for 300-dpi PNGs, pandoc with JMIR [n] citations
    for pdf in (SRC / "figures").glob("*.pdf"):
        if shutil.which("pdftoppm"):
            subprocess.run(["pdftoppm", "-r", "300", "-png", "-singlefile", str(pdf), str(pdf.with_suffix(""))], check=True)
        else:
            import pymupdf
            pymupdf.open(pdf)[0].get_pixmap(dpi=300).save(pdf.with_suffix(".png"))
    # JMIR takes the checklist as a separate Multimedia Appendix file: the DOCX is the manuscript only.
    (SRC / "manuscript.tex").write_text((SRC / "journal.tex").read_text(encoding="utf-8").replace("\\input{sections/appendix}", ""), encoding="utf-8")
    tex = flatten(SRC / "manuscript.tex")
    tex = re.sub(r"(\\includegraphics(\[[^\]]*\])?\{[^}]+)\.pdf\}", r"\1.png}", tex)
    tex = tex.replace(r"\title{\textbf{", r"\title{{")  # pandoc drops a bold-wrapped title
    # pandoc numbers \ref but not the captions themselves: prefix "Table N." / "Figure N." in LaTeX order
    count = {"table": 0, "figure": 0}

    def number(m):
        env = m.group(1)
        count[env] += 1
        return m.group(0) + rf"{env.capitalize()} {count[env]}. "
    tex = re.sub(r"\\begin\{(table|figure)\}(?:(?!\\end\{\1\}).)*?\\caption\{", number, tex, flags=re.S)
    (SRC / "flat.tex").write_text(tex, encoding="utf-8")
    # citeproc prints BibTeX "and others" as the word "others": give it a literal "et al." name instead
    bib = (SRC / "references.bib").read_text(encoding="utf-8")
    (SRC / "references_docx.bib").write_text(re.sub(r"\s+and\s+others\s*\}", " and {et al.}}", bib), encoding="utf-8")
    code = (
        "import pypandoc, sys\n"
        "pypandoc.convert_file('flat.tex', 'docx', outputfile=sys.argv[1], extra_args=["
        "'--citeproc', '--bibliography=references_docx.bib', '--csl=jmir.csl', '--resource-path=.',"
        "'--number-sections=false', '--metadata=link-citations:false'])\n")
    subprocess.run([py, "-c", code, str(OUT / "journal.docx")], cwd=SRC, check=True)
    print(f"built {OUT / 'journal.pdf'} and {OUT / 'journal.docx'}")


if __name__ == "__main__":
    main()
