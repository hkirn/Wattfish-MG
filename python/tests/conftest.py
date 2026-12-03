import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor")]
os.environ["MG4APP_DEMO"] = "1"
os.environ["MG4APP_DEMO_DELAY"] = "0"
