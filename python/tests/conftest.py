import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
GENERATED = ROOT / ".generated"

# Patched copy of saic_ismart_client_ng from the git submodule (as in the RPM)
subprocess.run(
    [sys.executable, str(ROOT.parent / "tools" / "build_saic.py"), str(GENERATED)],
    check=True,
    stdout=subprocess.DEVNULL,
)

sys.path[:0] = [str(ROOT), str(ROOT / "vendor"), str(GENERATED)]
os.environ["WATTFISH_DEMO"] = "1"
os.environ["WATTFISH_DEMO_DELAY"] = "0"
