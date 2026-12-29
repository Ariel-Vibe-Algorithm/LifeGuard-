# -*- coding: utf-8 -*-
"""models/clap_audio.onnx: the CLAP audio encoder (laion/clap-htsat-unfused, Apache-2.0; input = log-mel (1, 1, 1001, 64),
outputs = pooled 768-d, projected 512-d), exported from the research ONNX (exp_r95/emb_agent/clap_onnx.py, checked
against torch to 2.5e-5). Weights are stored as float16 with a Cast back to float32, so the computation stays float32
and the file fits in git (116 -> 59 MB). Checked on 543 real windows: SVM score max |diff| 0.0017, 0 decisions changed.
(int8 dynamic quantisation was tried and rejected: 30% of windows changed decision.)
Usage (python with the onnx package):  python m3/clap_onnx_fp16.py"""
import os, sys
E = os.environ.get("LG_EXP_R95", "C:/Users/admin/Downloads/LifeGuard_Windows_Refresh/lifeguard/research_data/exp_r95")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, E + "/emb_agent/pydeps_onnx")
import numpy as np, onnx
from onnx import numpy_helper, helper, TensorProto
m = onnx.load(E + "/emb_agent/clap_audio.onnx")
g = m.graph
new_inits, casts, n = [], [], 0
for init in list(g.initializer):
    if init.data_type == TensorProto.FLOAT and np.prod(init.dims) >= 1024:
        a = numpy_helper.to_array(init)
        h = numpy_helper.from_array(a.astype(np.float16), init.name + "__fp16")
        new_inits.append(h)
        casts.append(helper.make_node("Cast", [h.name], [init.name], to=TensorProto.FLOAT, name=init.name + "__cast"))
        g.initializer.remove(init); n += 1
g.initializer.extend(new_inits)
for c in reversed(casts):
    g.node.insert(0, c)
onnx.checker.check_model(m)
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "models", "clap_audio.onnx")
onnx.save(m, out)
print("converted", n, "tensors; size MB", os.path.getsize(out) / 1e6)
