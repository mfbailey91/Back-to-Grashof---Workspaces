"""Encode the deterministic browser capture frames without changing their content."""

import argparse
from pathlib import Path

from PIL import Image

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path)
    parser.add_argument("gif", type=Path)
    args = parser.parse_args()
    paths = sorted(args.frames.glob("*.png"))
    if len(paths) != 64:
        raise ValueError("Expected 32 frames per directed plane")
    palette_source = Image.open(paths[15]).convert("RGB")
    palette = palette_source.quantize(colors=192)
    frames = []
    for path in paths:
        with Image.open(path) as original:
            frames.append(
                original.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE)
            )
    frames[0].save(
        args.gif, save_all=True, append_images=frames[1:], duration=120, loop=0, optimize=True
    )
    with Image.open(args.gif) as result:
        assert result.n_frames == 64
        print(f"{result.n_frames} decoded frames at {result.size[0]}×{result.size[1]}")
