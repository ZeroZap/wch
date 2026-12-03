"""Run host SIM transcript and receiver tests (Clang or GCC, Python 3)."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--cc", default=shutil.which("clang") or shutil.which("gcc"))
args = parser.parse_args()
if not args.cc:
    raise SystemExit("Set --cc to a native Clang or GCC compiler.")

output = root / "build" / ("test_sim.exe" if sys.platform == "win32" else "test_sim")
output.parent.mkdir(exist_ok=True)
compiler = Path(args.cc)
flags = ["-fuse-ld=lld"] if sys.platform == "win32" and "clang" in compiler.name else []
subprocess.run([str(compiler), *flags, "-std=c11", "-Wall", "-Wextra", "-Werror",
                "-I", str(root / "firmware"), str(root / "firmware" / "card.c"),
                str(root / "firmware" / "batch.c"), str(root / "tests" / "test_sim.c"),
                "-o", str(output)], check=True)
subprocess.run([str(output)], check=True)
subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(root / "tests"),
                "-p", "test_*.py", "-v"], check=True)
