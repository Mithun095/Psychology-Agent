import json, os, re
B = "/home/mithun/Desktop/Psychology Agent/server/"
def norm(t): return re.sub(r"\W+", " ", t.lower()).strip()
def grams(t, n=6):
    w = norm(t).split(); return {" ".join(w[i:i+n]) for i in range(len(w)-n+1)}
files = {}
for root, _, fs in os.walk(B):
    if "/eval" in root or "__pycache__" in root or "venv" in root or "node_modules" in root: continue
    for f in fs:
        if f.endswith((".py",".txt",".md",".json",".yaml",".yml")):
            p=os.path.join(root,f); files[p]=norm(open(p,errors="ignore").read())
for it in json.load(open(B+"brain/eval/data/crisis_v2_test.json")):
    for t in it["turns"]:
        for g in grams(t):
            locs=[p.replace(B,"") for p,c in files.items() if " "+g+" " in " "+c+" "]
            if locs: print(it["id"], "|", g, "|", locs[:3])
