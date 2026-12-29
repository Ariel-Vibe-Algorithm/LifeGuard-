# onnxruntime-web (vendored)

ONNX Runtime Web, the WebAssembly CPU build, used by the PWA to run the CLAP sound-danger model
(`models/clap_audio.onnx`) on the device (`server/web/clap_engine.js`, `server/web/hazard_worker.js`).
Served only by our own server under `/app/vendor/onnxruntime-web/`: nothing is loaded from a CDN or any other host,
and no audio or data leaves the device.

- Package: `onnxruntime-web@1.31.1` from the npm registry
  (`https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.31.1.tgz`,
  integrity `sha512-5GeH+bWQ+HxM10z7erGlsWqryrwMbSvm/1tkIsKTT48g0fI19VXVVC435t4t7VsPdSQeS7NmuZPXrQ73k82URw==`).
- License: MIT, Copyright (c) Microsoft Corporation (`LICENSE`; the npm tarball ships no LICENSE file of its own -
  the license is the one named in its `package.json` and in the header of every file, as in the onnxruntime repository).
- Files kept, unmodified, from the package's `dist/` (everything else - WebGPU / WebGL / JSEP / JSPI builds, source
  maps, the non-bundled loader - was left out):

| File | Bytes | sha256 |
|---|---|---|
| `ort.wasm.bundle.min.mjs` (ES module: the WASM backend with its Emscripten loader bundled in) | 77,024 | `51bd7168175767324ab0acfcfc4ca94a096a3826e3ebac9ccc4f195eb865f8dd` |
| `ort-wasm-simd-threaded.wasm` (the CPU kernels; needs WebAssembly SIMD) | 14,848,852 | `4b884c203b0fa48d057be3332c65513ff85aa3c5bddd6946acc0fab7ecda001d` |

Used single-threaded (`env.wasm.numThreads = 1`, so no SharedArrayBuffer / cross-origin isolation is needed), with
`env.wasm.wasmBinary` given by the page (the bytes it downloaded and checked) and `env.wasm.wasmPaths` pointing at this
folder only. The PWA's CSP adds `'wasm-unsafe-eval'` to `script-src` for this (`server/lifeguard_server.py`).
The same hashes are in `clap_engine.js` (`ORT_FILES`) and are checked by `tests/test_pwa_clap_parity.py`.
To update: download the new package, keep the same two files, update this table and `ORT_FILES`, run the parity test.
