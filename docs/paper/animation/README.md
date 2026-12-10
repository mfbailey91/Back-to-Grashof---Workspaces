# PA-02B Stage 3 — Planar atlas animation

[Main MP4](planar-atlas.mp4) · [Lightweight MP4](preview.mp4) ·
[Timing and source hashes](timing.json) · [Validated frame states](states.ndjson)

The 36-second sequence compares two arm designs at restricted and full-heading
targets. It holds the mechanism fixed during heading sweeps and labels the
change of design. The 2D slice, square bipyramid, physical arm, and workspace
all use the same state.

| Still | Time | Formats |
| --- | ---: | --- |
| Arm 1, restricted headings | 1.5 s | [SVG](stills/arm1-restricted.svg) · [PDF](stills/arm1-restricted.pdf) · [PNG](stills/arm1-restricted.png) |
| Arm 1, full heading | 10.5 s | [SVG](stills/arm1-complete.svg) · [PDF](stills/arm1-complete.pdf) · [PNG](stills/arm1-complete.png) |
| Design change | 15.5 s | [SVG](stills/design-change.svg) · [PDF](stills/design-change.pdf) · [PNG](stills/design-change.png) |
| Arm 2, restricted headings | 20.5 s | [SVG](stills/arm2-restricted.svg) · [PDF](stills/arm2-restricted.pdf) · [PNG](stills/arm2-restricted.png) |
| Arm 2, full heading | 34.67 s | [SVG](stills/arm2-complete.svg) · [PDF](stills/arm2-complete.pdf) · [PNG](stills/arm2-complete.png) |

## Regeneration and checks

Run from the repository root with the Python dependencies, Playwright, Chrome,
and the macOS Swift toolchain. Set `PA02B_PLAYWRIGHT_MODULE` and
`PA02B_CHROME_PATH` if using explicit tool paths.

```bash
PYTHONPATH=src python -B docs/paper/interactive/build_stage2.py
stage3_out=outputs/parameter_atlas/planar-animation
node docs/paper/interactive/render_stage3.cjs docs/paper/interactive/planar_parameter_space.html "$stage3_out"
PYTHONPATH=src python -B docs/paper/interactive/check_stage3_frames.py "$stage3_out/states.ndjson"
swiftc docs/paper/interactive/encode_stage3.swift -o "$stage3_out/encode_stage3"
"$stage3_out/encode_stage3" "$stage3_out/frames" "$stage3_out/planar-atlas.mp4" 1080 30 1
"$stage3_out/encode_stage3" "$stage3_out/frames" "$stage3_out/preview.mp4" 1080 10 3
node docs/paper/interactive/check_stage3_mp4.cjs "$stage3_out/planar-atlas.mp4" 1080 30
node docs/paper/interactive/check_stage3_mp4.cjs "$stage3_out/preview.mp4" 360 10
```

The renderer binds checkpoints to the HTML, adapter, timeline, browser, and
renderer. All 1,080 classifications and poses agreed with the independent
Python check. Maximum FK position residual was \(9.49\times10^{-16}\) m, and the
largest consecutive joint displacement was 0.04291 m rounded up. The MP4 tables
contain 1,080 samples at 30 fps and 360 samples at 10 fps. Both files decoded and
sought to 15.5 seconds in Chrome. All five vector PDFs were rendered and
visually inspected. A repeat frame set matched all 1,080 PNG hashes.
