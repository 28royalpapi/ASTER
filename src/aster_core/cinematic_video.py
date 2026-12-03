"""Mux a verified, numbered ASTER Atom PPM frame sequence into a local MP4."""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
from pathlib import Path


def _ppm_tokens(path: Path) -> tuple[int, int, int]:
    """Read the PPM P6 header without loading the image into memory."""
    tokens: list[bytes] = []
    with path.open("rb") as stream:
        while len(tokens) < 4:
            byte = stream.read(1)
            if not byte:
                raise ValueError(f"{path.name}: truncated PPM header")
            if byte in b" \t\r\n":
                continue
            if byte == b"#":
                stream.readline()
                continue
            token = byte
            while True:
                byte = stream.read(1)
                if not byte or byte in b" \t\r\n":
                    break
                if byte == b"#":
                    stream.readline()
                    break
                token += byte
            tokens.append(token)
    if tokens[0] != b"P6":
        raise ValueError(f"{path.name}: expected binary PPM P6, got {tokens[0]!r}")
    try:
        width, height, maximum = (int(x) for x in tokens[1:4])
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{path.name}: invalid PPM dimensions or max value") from exc
    if width <= 0 or height <= 0 or maximum <= 0 or maximum > 65535:
        raise ValueError(f"{path.name}: unsupported PPM width, height or max value")
    return width, height, maximum


def validate_frame_sequence(
    input_dir: str | Path, *, prefix: str, start_frame: int, end_frame: int
) -> dict[str, object]:
    folder = Path(input_dir).expanduser().resolve()
    if not folder.is_dir():
        raise ValueError(f"Frame directory does not exist: {folder}")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", prefix):
        raise ValueError("prefix may contain only letters, digits, '_' and '-'")
    if isinstance(start_frame, bool) or isinstance(end_frame, bool) or start_frame < 0 or end_frame < start_frame:
        raise ValueError("Frame range must be non-negative and end_frame >= start_frame")
    count = end_frame - start_frame + 1
    if count > 2_000_001:
        raise ValueError("Frame sequence exceeds the supported maximum of 2,000,001 frames")
    expected = [folder / f"{prefix}_{frame:06d}.ppm" for frame in range(start_frame, end_frame + 1)]
    missing = [p.name for p in expected if not p.is_file()]
    if missing:
        preview = ", ".join(missing[:8])
        more = f" (and {len(missing)-8} more)" if len(missing) > 8 else ""
        raise ValueError(f"Frame sequence has missing files: {preview}{more}")
    dimensions = _ppm_tokens(expected[0])
    for image_path in expected[1:]:
        current = _ppm_tokens(image_path)
        if current != dimensions:
            raise ValueError(f"{image_path.name}: PPM dimensions/max value {current} differ from first frame {dimensions}")
    width, height, maximum = dimensions
    return {
        "directory": str(folder), "prefix": prefix, "start_frame": start_frame,
        "end_frame": end_frame, "frame_count": count, "width": width,
        "height": height, "max_value": maximum, "input_pattern": str(folder / f"{prefix}_%06d.ppm")
    }


def mux_ppm_sequence(
    input_dir: str | Path, output_path: str | Path, *, prefix: str = "aster_frame",
    start_frame: int = 0, end_frame: int, fps: int = 24,
    ffmpeg_path: str | None = None, overwrite: bool = False,
) -> dict[str, object]:
    if isinstance(fps, bool) or not isinstance(fps, int) or not 1 <= fps <= 120:
        raise ValueError("fps must be an integer from 1 to 120")
    checked = validate_frame_sequence(input_dir, prefix=prefix, start_frame=start_frame, end_frame=end_frame)
    if checked["width"] % 2 or checked["height"] % 2:
        raise ValueError("H.264 yuv420p requires even image width and height; render an even-sized frame sequence")
    executable = ffmpeg_path or shutil.which("ffmpeg")
    if not executable:
        raise RuntimeError("FFmpeg was not found. Install a local FFmpeg build or supply --ffmpeg-path.")
    output = Path(output_path).expanduser().resolve()
    if output.suffix.lower() != ".mp4":
        raise ValueError("Output path must end in .mp4")
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() and not overwrite:
        raise FileExistsError(f"Output already exists: {output}; pass --overwrite to replace it")

    command = [
        str(executable), "-hide_banner", "-loglevel", "error",
        "-y" if overwrite else "-n",
        "-framerate", str(fps), "-start_number", str(start_frame),
        "-i", str(checked["input_pattern"]),
        "-frames:v", str(checked["frame_count"]),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(output),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise RuntimeError(
            f"FFmpeg failed with exit code {completed.returncode}: "
            f"{(completed.stderr or completed.stdout).strip()[-3000:]}"
        )
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("FFmpeg reported success but did not produce a non-empty MP4")
    return {
        **checked, "fps": fps, "output": str(output), "output_bytes": output.stat().st_size,
        "codec": "libx264", "pixel_format": "yuv420p", "status": "muxed"
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Mux ASTER's verified PPM frame sequence to MP4 using local FFmpeg")
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--prefix", default="aster_frame")
    parser.add_argument("--start-frame", type=int, default=0)
    parser.add_argument("--end-frame", type=int, required=True)
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--ffmpeg-path")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    result = mux_ppm_sequence(
        args.input_dir, args.output, prefix=args.prefix, start_frame=args.start_frame,
        end_frame=args.end_frame, fps=args.fps, ffmpeg_path=args.ffmpeg_path,
        overwrite=args.overwrite
    )
    import json
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
