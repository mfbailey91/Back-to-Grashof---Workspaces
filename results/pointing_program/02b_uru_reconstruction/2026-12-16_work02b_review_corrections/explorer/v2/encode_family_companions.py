"""Encode browser-captured family frames and index their printable artifacts."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from shutil import copyfile

from PIL import Image

SUPPORTED_GROUPS = {("B", "C", "D"), ("F", "G")}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def encode(folder: Path, target: Path, count: int, duration: int) -> dict[str, object]:
    paths = sorted(folder.glob("*.png"))
    expected = [f"{i:03d}.png" for i in range(count)]
    if [p.name for p in paths] != expected:
        raise ValueError(f"Expected the contiguous capture frames in {folder}")
    images = []
    for path in paths:
        with Image.open(path) as original:
            images.append(original.convert("RGB"))
    width = max(img.width for img in images)
    height = max(img.height for img in images)
    palette_sheet = Image.new("RGB", (8 * 180, 118), "#ffffff")
    for i in range(8):
        cell = images[round(i * (count - 1) / 7)].copy()
        cell.thumbnail((180, 118), Image.Resampling.LANCZOS)
        palette_sheet.paste(cell, (180 * i, 0))
    palette = palette_sheet.quantize(colors=224)
    quantized = []
    for original in images:
        canvas = Image.new("RGB", (width, height), "#ffffff")
        canvas.paste(original, (0, 0))
        quantized.append(canvas.quantize(palette=palette, dither=Image.Dither.NONE))
    quantized[0].save(
        target, save_all=True, append_images=quantized[1:], duration=duration,
        loop=0, optimize=True,
    )
    with Image.open(target) as decoded:
        if decoded.n_frames != count or decoded.size != (width, height):
            raise ValueError(f"Unexpected decoded animation length or dimensions: {target}")
        for i in range(count):
            decoded.seek(i)
            if decoded.info["duration"] != duration:
                raise ValueError(f"Unexpected duration for animation frame {i}: {target}")
    return {"widthPx": width, "heightPx": height, "frames": count, "frameDurationMs": duration}


def pdf_dimensions(path: Path) -> dict[str, object]:
    data = path.read_bytes()
    if not data.startswith(b"%PDF-"):
        raise ValueError(f"Expected a printable PDF: {path}")
    pages = len(re.findall(rb"/Type\s*/Page(?=[\s/>])", data))
    boxes = re.findall(rb"/MediaBox\s*\[\s*([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s*\]", data)
    if pages != 1 or len(boxes) != 1:
        raise ValueError(f"Expected one printable page and a media box: {path}")
    x1, y1, x2, y2 = (float(n) for n in boxes[0])
    return {"pages": pages, "widthPt": x2 - x1, "heightPt": y2 - y1}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    run = json.loads((args.capture / "capture-run.json").read_text(encoding="utf-8"))
    duration = int(run["gifFrameDurationMs"])
    products = {}
    families = tuple(sorted(run["captures"]))
    if families not in SUPPORTED_GROUPS:
        raise ValueError(f"Unsupported family capture set: {families}")
    for family in families:
        folder = args.capture / family
        capture = run["captures"][family]
        for subdir, name, frames in (
            ("plane", "plane-comparison", capture["planeFrames"]),
            ("joint", "articulated-joint-demo", capture["jointFrames"]),
        ):
            image = args.output / f"{family}-{name}.gif"
            info = encode(folder / subdir, image, frames, duration)
            products[image.name] = {"family": family, **info, "sha256": digest(image)}
        pdf = args.output / f"{family}-pointing-slide.pdf"
        copyfile(folder / "pointing-slide.pdf", pdf)
        products[pdf.name] = {"family": family, **pdf_dimensions(pdf), "sha256": digest(pdf)}
    run["recordedPoses"] = {
        "count": len(json.loads((args.capture / "browser-poses.json").read_text(encoding="utf-8"))),
        "rawSha256": digest(args.capture / "browser-poses.json"),
    }
    run["artifacts"] = products
    (args.output / "manifest.json").write_text(
        json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for name, info in products.items():
        print(name, info)


if __name__ == "__main__":
    main()
