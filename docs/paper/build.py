"""Build paper.pdf: fill @@PLACEHOLDERS@@ from fill.json into build/, then pdflatex + bibtex.

  python3 docs/paper/build.py
"""
import json, re, shutil, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
B = HERE / "build"
fill = json.loads((HERE / "fill.json").read_text()) if (HERE / "fill.json").exists() else {}
if B.exists():
    shutil.rmtree(B)
shutil.copytree(HERE, B, ignore=shutil.ignore_patterns("build", "*.aux", "*.log"))
for f in (B / "sections").glob("*.tex"):
    s = f.read_text()
    s = re.sub(r"@@(\w+)@@", lambda m: fill.get(m.group(1), ""), s)
    f.write_text(s)
for cmd in (["pdflatex", "-interaction=nonstopmode", "paper.tex"], ["bibtex", "paper"],
            ["pdflatex", "-interaction=nonstopmode", "paper.tex"], ["pdflatex", "-interaction=nonstopmode", "paper.tex"]):
    subprocess.run(cmd, cwd=B, capture_output=True)
log = (B / "paper.log").read_text(errors="ignore")
errs = [l for l in log.splitlines() if l.startswith("!")]
undef = sorted(set(re.findall(r"(?:Citation|Reference) `([^']+)' .*undefined", log)))
print("errors:", errs[:5] or "none", "| undefined:", undef or "none")
print("pages:", re.search(r"Output written on paper.pdf \((\d+) pages", log).group(1) if "Output written" in log else "NO PDF")
