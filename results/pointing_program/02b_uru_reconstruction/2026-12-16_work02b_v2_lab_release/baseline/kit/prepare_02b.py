"""Rehearse the reviewed overlay. Optional install only into a fresh, distinct Git worktree."""
import argparse, hashlib, json, shutil, subprocess, tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent
PATCH = KIT / "Work_02_URU.patch"
DATA = json.loads((KIT / "reviewed_files.json").read_text())
BASE = DATA["head"]
DEFAULT = Path.home()/".codex/worktrees/pointing-program-01/Back-to-Grashof---Workspaces"

def require(flag, message):
    if not flag:
        raise SystemExit(message)

def git(folder, *args):
    return subprocess.check_output(["git", *args], cwd=folder)

def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def local(folder, path):
    f = folder / path
    require(not f.is_symlink() and f.resolve().is_relative_to(folder), "Unsafe path " + path)
    return f

def verify(folder, files):
    for path, expected in files.items():
        f = local(folder,path)
        require((not f.exists()) if expected is None else f.is_file() and digest(f) == expected,
                f"Version mismatch at {f}. Preserve both versions and reconcile in a new location.")

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, default=DEFAULT)
    ap.add_argument("--install-into",type=Path,help="A separate, clean worktree created for Work 02B")
    args=ap.parse_args()
    source=args.source.resolve()
    require(git(source,"rev-parse","HEAD").decode().strip()==BASE,"Source HEAD differs from the reviewed commit.")
    require(digest(PATCH)==DATA["patch"],"The integrated patch has changed.")
    verify(source,DATA["overlay"])
    verify(source,DATA["base_targets"])
    workfiles=sorted(set(DATA["overlay"])|set(DATA["after"]))
    with tempfile.TemporaryDirectory(prefix="uru02b-") as tmp:
        stage=Path(tmp).resolve()
        for name in workfiles:
            f=local(source,name)
            if f.is_file():
                to=local(stage,name)
                to.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(f,to)
        verify(stage,DATA["overlay"])
        verify(stage,DATA["base_targets"])
        # Keep git apply independent of any worktree enclosing the temp directory.
        git(stage,"init","-q")
        git(stage,"apply","--check",str(PATCH))
        git(stage,"apply",str(PATCH))
        expected={**DATA["overlay"],**DATA["after"]}
        verify(stage,expected)
        print("Verified",len(DATA["overlay"]),"corrective files and",len(DATA["after"]),"patched files.")
        if args.install_into is None:
            print("Rehearsal passed. No checkout changed.")
            return
        target=args.install_into.resolve()
        require(target!=source and Path(git(target,"rev-parse","--show-toplevel").decode().strip()).resolve()==target,
                "Specify the root of a different worktree.")
        require(git(target,"rev-parse","HEAD").decode().strip()==BASE and
                git(target,"branch","--show-current").decode().strip().startswith("research/uru-02b"),
                "Use a dedicated research/uru-02b branch at the reviewed commit.")
        require(not git(target,"status","--porcelain","-uall"),"Target must be clean.")
        tracked=set(git(target,"ls-files","-z").decode().split("\0"))
        for name in workfiles:
            dst=local(target,name)
            require(name in tracked or not dst.exists(),f"Would overwrite an untracked path {dst}")
        for name in workfiles:
            dst=local(target,name)
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(stage/name,dst)
        verify(target,expected)
        print("Integrated files verified in",target)
        print("No files staged or committed.")
if __name__=="__main__":
    main()
