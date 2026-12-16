# OCR findings so far (spike, before EkaCare images)

Measured on the synthetic basic page rendered at 200 DPI (1656×2342 px), Windows 11, CPU only.

| Engine | Works? | Word-level boxes | Time for one page |
|---|---|---|---|
| RapidOCR 3.10.1 (ONNX Runtime) | Yes, out of the box | Yes (`return_word_box=True`) | a few seconds |
| PaddleOCR 3.8.0 / paddlepaddle 3.3.1 | Crashes in oneDNN (`ConvertPirAttribute2RuntimeAttribute not support`) unless `enable_mkldnn=False` | Yes (`text_word_region`) | ~290–300 s (measured twice) |

Real-photo quality comparison pending the EkaCare images.
