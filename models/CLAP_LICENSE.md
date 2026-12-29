# models/clap_audio.onnx

The audio encoder (with its projection layer) of **CLAP** (`laion/clap-htsat-unfused`, LAION),
https://huggingface.co/laion/clap-htsat-unfused, licensed under the **Apache License 2.0**.
Paper: Wu et al., "Large-scale Contrastive Language-Audio Pretraining with Feature Fusion and Keyword-to-Caption
Augmentation", arXiv:2211.06687.

Changes: we exported only the audio branch to ONNX and stored its weights as float16 (they are cast back to
float32 when the model runs; `m3/clap_onnx_fp16.py`). The SVM on top of it (`sound_danger_clap.npz`) is ours,
trained on the Freesound collection (`m3/export_clap_model.py`).

It runs on the device through onnxruntime. No audio is sent anywhere.
