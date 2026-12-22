from PyInstaller.utils.hooks import collect_submodules, collect_data_files, collect_dynamic_libs
import os
hidden=[]
for package in ("speech_recognition","sounddevice","cv2","PIL","tkintermapview","pyttsx3","gtts","serial","pycaw","comtypes","onnxruntime","ai_edge_litert"):
    try: hidden += collect_submodules(package)
    except Exception: pass
datas=[("content", "content")]  # הנחיות החירום (נדרש - בלעדיו מרכז הבטיחות ריק)
# עזרה ראשונה אופליין: המדריכים, המקורות ואוצר המילים לחיפוש (בלעדיהם המסך מציג רק 101)
datas += [("first_aid/content", "first_aid/content"), ("first_aid/synonyms.json", "first_aid"),
          ("first_aid/supplement_policy.json", "first_aid")]   # content/ כולל supplements/ (חבילות הרחבה)
datas += [("safe_places/safe_places_il.json", "safe_places")]   # מקומות בטוחים מובנים (עובד בלי אינטרנט)
datas += [("models", "models")]   # מודלי הקול והאזור (sound_danger, clap_audio.onnx, area_risk). בלעדיהם אין זיהוי סכנה בקול
# YAMNet אינו במאגר (tools/get_yamnet.py). audio_intel.analyze לא מתחיל בלעדיו, ואז גם CLAP לא רץ - לכן עוצרים את הבנייה
YAMNET="research/models/yamnet/yamnet_float_embeddings.tflite"
if not os.path.exists(os.path.join(SPECPATH, YAMNET)): raise SystemExit("Missing "+YAMNET+" - run: python tools/get_yamnet.py")
datas += [(YAMNET, "research/models/yamnet")]
binaries=collect_dynamic_libs("ai_edge_litert")
try: datas += collect_data_files("onnxruntime")
except Exception: pass
try: datas += collect_data_files("tkintermapview")
except Exception: pass
# unittest נשאר: scipy.signal טוען אותו (numpy.testing), ובלעדיו מודל CLAP לא רץ ב-EXE
a=Analysis(["main.py"], pathex=[], binaries=binaries, datas=datas, hiddenimports=hidden,
           hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=["pytest"], noarchive=False)
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,a.binaries,a.datas,[],name="LifeGuard",debug=False,
        bootloader_ignore_signals=False,strip=False,upx=True,console=False,
        disable_windowed_traceback=False)
