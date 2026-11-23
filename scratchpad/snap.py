import os,subprocess,sys,tempfile
from pathlib import Path
path=Path(sys.argv[1]); name=path.name; big=int(float(sys.argv[2])*1048576); extra_ex=sys.argv[3:]
EXC=[":(exclude,glob)**/.venv*/**",":(exclude,glob)**/venv/**",":(exclude,glob)**/node_modules/**",":(exclude,glob)**/__pycache__/**"]+[f":(exclude){e}" for e in extra_ex]
def g(*a,env=None):
    r=subprocess.run(["git",*a],cwd=path,capture_output=True,text=True,encoding="utf-8",errors="replace",env=env)
    if r.returncode: raise SystemExit(f"git {a[:2]}: {r.stderr[-500:]}")
    return r.stdout.strip()
fd,idx=tempfile.mkstemp(prefix="bk-index-");os.close(fd);env={**os.environ,"GIT_INDEX_FILE":idx}
g("read-tree","HEAD",env=env); g("add","-A","--",".",*EXC,env=env)
left=[]
for f in g("diff","--cached","--name-only","--diff-filter=AM","HEAD",env=env).splitlines():
    p=path/f
    if p.is_file() and p.stat().st_size>big: g("rm","-q","--cached","--",f,env=env); left.append(f)
tree=g("write-tree",env=env)
sha=g("commit-tree",tree,"-p","HEAD","-m",f"Backup of uncommitted work in {name}, 2026-11-24\n\nSnapshot only; checkout untouched.\nLeft out: {left}")
os.unlink(idx)
print("SHA",sha,"left",left)
