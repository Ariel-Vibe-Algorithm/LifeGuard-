"""Work folder for the downloaded data (git-ignored); every script here runs from it."""
import os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "research_data" / "violence_v2"
DATA = Path(__file__).resolve().parent / "dataset"        # the dataset, in git
WORK.mkdir(parents=True, exist_ok=True)
os.chdir(WORK)
