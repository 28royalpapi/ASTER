from pathlib import Path
import os
import pytest
from aster_core.cinematic_video import validate_frame_sequence, mux_ppm_sequence


def write_ppm(path: Path, width=4, height=2):
    path.write_bytes(f"P6\n{width} {height}\n255\n".encode("ascii") + bytes([10, 20, 30]) * width * height)


def test_validate_complete_ppm_sequence_and_dimensions(tmp_path):
    for frame in range(2, 5):
        write_ppm(tmp_path / f"aster_frame_{frame:06d}.ppm")
    result=validate_frame_sequence(tmp_path,prefix="aster_frame",start_frame=2,end_frame=4)
    assert result["frame_count"]==3
    assert result["width"]==4 and result["height"]==2


def test_missing_frame_is_rejected(tmp_path):
    write_ppm(tmp_path / "aster_frame_000000.ppm")
    with pytest.raises(ValueError,match="missing files"):
        validate_frame_sequence(tmp_path,prefix="aster_frame",start_frame=0,end_frame=1)


def test_mismatched_frame_dimensions_are_rejected(tmp_path):
    write_ppm(tmp_path / "aster_frame_000000.ppm",4,2)
    write_ppm(tmp_path / "aster_frame_000001.ppm",6,2)
    with pytest.raises(ValueError,match="differ from first frame"):
        validate_frame_sequence(tmp_path,prefix="aster_frame",start_frame=0,end_frame=1)


def test_non_binary_or_invalid_ppm_header_is_rejected(tmp_path):
    (tmp_path/"aster_frame_000000.ppm").write_bytes(b"P3\n4 2\n255\n0 0 0\n")
    with pytest.raises(ValueError,match="binary PPM P6"):
        validate_frame_sequence(tmp_path,prefix="aster_frame",start_frame=0,end_frame=0)


def test_mux_uses_ffmpeg_without_shell_and_creates_mp4(tmp_path):
    frames=tmp_path/"frames"; frames.mkdir()
    for frame in range(2):
        write_ppm(frames/f"aster_frame_{frame:06d}.ppm")
    fake=tmp_path/"ffmpeg"
    fake.write_text("#!/usr/bin/env python3\nimport pathlib,sys\npathlib.Path(sys.argv[-1]).write_bytes(b'mp4-test')\n")
    fake.chmod(0o755)
    output=tmp_path/"movie.mp4"
    result=mux_ppm_sequence(frames,output,prefix="aster_frame",start_frame=0,end_frame=1,
                            fps=24,ffmpeg_path=str(fake))
    assert result["status"]=="muxed"
    assert output.read_bytes()==b"mp4-test"


def test_odd_width_rejected_for_yuv420p(tmp_path):
    write_ppm(tmp_path/"aster_frame_000000.ppm",3,2)
    with pytest.raises(ValueError,match="even image width"):
        mux_ppm_sequence(tmp_path,tmp_path/"movie.mp4",start_frame=0,end_frame=0,ffmpeg_path="ffmpeg")


def test_output_must_be_mp4_and_existing_file_needs_overwrite(tmp_path):
    write_ppm(tmp_path/"aster_frame_000000.ppm")
    with pytest.raises(ValueError,match="end in .mp4"):
        mux_ppm_sequence(tmp_path,tmp_path/"movie.mov",start_frame=0,end_frame=0,ffmpeg_path="ffmpeg")
    output=tmp_path/"movie.mp4"; output.write_bytes(b"old")
    with pytest.raises(FileExistsError):
        mux_ppm_sequence(tmp_path,output,start_frame=0,end_frame=0,ffmpeg_path="ffmpeg")
