# -*- coding: utf-8 -*-
"""
Packaged EXE (PyInstaller onefile): shipped files are unpacked next to the code, the EXE sits in another folder.
Model lookups that used only the EXE's folder found nothing, so audio_intel.analyze returned None and no sound
detector ran (CLAP included) while the app still reported the model as available.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = r"""
import os, sys
root, exe_dir = sys.argv[1:3]
sys.path.insert(0, root)
sys.frozen, sys.executable = True, os.path.join(exe_dir, "LifeGuard.exe")
import config, audio_intel, hazard_monitor, acoustic_ai_module
assert os.path.samefile(config.BASE_DIR, exe_dir)
assert os.path.samefile(os.path.dirname(config.DATA_DIR), exe_dir)      # user data stays next to the EXE
assert audio_intel.load() and audio_intel._v2_path()
assert hazard_monitor.load_sequence_rule()
yam, head = acoustic_ai_module._paths()
assert head and (yam or not os.path.exists(os.path.join(root, "research", "models", "yamnet",
                                                       "yamnet_float_embeddings.tflite")))
only = os.path.join(exe_dir, "models"); os.makedirs(only)
open(os.path.join(only, "extra.bin"), "w").close()
assert os.path.samefile(config.resource_path("models", "extra.bin"), os.path.join(only, "extra.bin"))
print("OK")
"""


def test_shipped_models_are_found_when_the_exe_is_in_another_folder(tmp_path):
    r = subprocess.run([sys.executable, "-c", SCRIPT, ROOT, str(tmp_path)], cwd=str(tmp_path), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0 and "OK" in r.stdout, r.stderr[-2000:]
