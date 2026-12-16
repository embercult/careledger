# OCR bake-off on EkaCare lab-report images (spike)

| Image | Engine | Words | Seconds (CPU) | Mean confidence | Values read exactly (of 5, manual) |
|---|---|---|---|---|---|
| eka_001.png | rapidocr | 203 | 23.5 | 0.988 | _ |
| eka_002.png | rapidocr | 128 | 12.2 | 0.992 | 6/6 (12.4, 3,700, 78, 4.50, 1.26, Lakhs/cmm.) |
| eka_003.png | rapidocr | 162 | 13.9 | 0.984 | _ |
| eka_004.png | rapidocr | 105 | 8.1 | 0.999 | 5/5 (5.0, <5.7, 5.7-6.4, >6.4, HPLC.) |
| eka_005.png | rapidocr | 237 | 15.1 | 0.989 | 6/6 (6.20, 1.26, 0.29, 118, 42.0, 22/Dec/2023) |
| eka_006.png | rapidocr | 262 | 17.7 | 0.998 | _ |
| eka_007.png | rapidocr | 211 | 16.9 | 0.986 | _ |
| eka_008.png | rapidocr | 216 | 11.5 | 0.995 | _ |
| eka_009.png | rapidocr | 145 | 11.9 | 0.988 | _ |
| eka_012.png | rapidocr | 109 | 11.7 | 0.985 | _ |

Scores: exact-token checks of values printed on the page (checked by Claude against the image, author delegated).
