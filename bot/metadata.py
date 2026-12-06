"""Bounded, best-effort metadata extraction for uploaded files."""
import json
import subprocess
import zipfile
from pathlib import Path

def extract_metadata(path, filename=None):
    path = Path(path)
    result = {"extension": path.suffix.lower(), "size_bytes": path.stat().st_size}
    try:
        from PIL import Image
        with Image.open(path) as image:
            result.update({"kind": "image", "format": image.format, "width": image.width, "height": image.height, "mode": image.mode, "frames": getattr(image, "n_frames", 1)})
            return result
    except Exception:
        pass
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()[:10000]
            result.update({"kind": "archive", "entries": len(entries), "uncompressed_bytes": sum(item.file_size for item in entries), "encrypted_entries": sum(bool(item.flag_bits & 1) for item in entries)})
            return result
    except (zipfile.BadZipFile, OSError, ValueError):
        pass
    try:
        completed = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,bit_rate:stream=codec_type,codec_name,width,height,sample_rate,channels", "-of", "json", str(path)], capture_output=True, text=True, timeout=8, check=False)
        if completed.returncode == 0 and completed.stdout:
            data = json.loads(completed.stdout)
            fmt = data.get("format", {})
            result.update({"kind": "media", "duration_seconds": round(float(fmt.get("duration", 0) or 0), 3), "bit_rate": int(fmt.get("bit_rate", 0) or 0), "streams": [{key: stream[key] for key in ("codec_type", "codec_name", "width", "height", "sample_rate", "channels") if key in stream} for stream in data.get("streams", [])[:8]]})
            return result
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError):
        pass
    if path.suffix.lower() == ".pdf":
        try:
            with path.open("rb") as stream:
                result["kind"] = "pdf"
                result["pdf_signature"] = stream.read(5) == b"%PDF-"
        except OSError:
            pass
    return result
