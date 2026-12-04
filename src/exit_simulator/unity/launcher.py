"""Helper to launch a standalone Unity client executable with startup CLI bootstrap args."""

from pathlib import Path
import subprocess


def launch_unity_client(
    executable_path: str | Path,
    bridge_ws_url: str,
    scene_name: str = "WarRoom",
) -> subprocess.Popen[bytes]:
    """Spawn a standalone Unity Player with startup CLI flags for bridge URL and initial scene."""
    exe = Path(executable_path)
    if not exe.exists():
        raise FileNotFoundError(f"Unity executable not found: {exe}")

    cmd = [
        str(exe),
        "--bridge-url",
        bridge_ws_url,
        "--scene",
        scene_name,
    ]
    return subprocess.Popen(cmd)
