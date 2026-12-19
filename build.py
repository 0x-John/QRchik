"""Build in an isolated venv: python build.py --dist ... --work ..."""
import argparse
import os
import subprocess
import sys
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--dist", default="dist")
parser.add_argument("--work", default="build")
args = parser.parse_args()
root = Path(__file__).resolve().parent
work = Path(args.work).resolve()
work.mkdir(parents=True, exist_ok=True)
environment = os.environ.copy()
environment["PYINSTALLER_CONFIG_DIR"] = str(work / "config")
# Do not collect similarly named system DLLs from unrelated developer tools.
if os.name == "nt":
    windir = Path(os.environ.get("WINDIR", "C:/Windows"))
    environment["PATH"] = os.pathsep.join([str(Path(sys.executable).parent), str(Path(sys.base_prefix)), str(windir / "System32"), str(windir)])
subprocess.run([
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--noupx",
    "--onedir", "--windowed", "--name", "Keylock", "--icon", str(root / "assets/keylock.ico"),
    "--version-file", str(root / "assets/windows-version.txt"),
    "--distpath", str(Path(args.dist).resolve()), "--workpath", str(work / "cache"),
    "--specpath", str(work), "--paths", str(root), str(root / "main.py"),
    "--add-data", str(root / "assets/fonts") + os.pathsep + "assets/fonts",
    "--add-data", str(root / "assets/keylock.ico") + os.pathsep + "assets",
    "--add-data", str(root / "assets/translations") + os.pathsep + "assets/translations",
], check=True, env=environment)
