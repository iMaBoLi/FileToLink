"""ClamAV file scanning helpers. Uploads fail closed when scanning is enabled."""
import os
import subprocess

def scan_file(path):
    enabled = os.getenv("CLAMAV_ENABLED", "true").strip().lower() not in {"0", "false", "no", "off"}
    if not enabled:
        return {"status": "disabled", "message": "Scanning is disabled"}
    try:
        result = subprocess.run(["clamscan", "--no-summary", str(path)], capture_output=True, text=True, timeout=180, check=False)
    except FileNotFoundError:
        return {"status": "unavailable", "message": "ClamAV executable is missing"}
    except subprocess.TimeoutExpired:
        return {"status": "unavailable", "message": "ClamAV scan timed out"}
    if result.returncode == 0:
        return {"status": "clean", "message": "No threats found"}
    if result.returncode == 1:
        return {"status": "infected", "message": (result.stdout or result.stderr)[-1000:]}
    return {"status": "unavailable", "message": (result.stderr or result.stdout)[-1000:]}
