import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_privacy_check_blocks_private_path_without_echoing_it() -> None:
    sentinel = ".private/SOKRAT-PRIVACY-PATH-SENTINEL.txt"
    result = subprocess.run(
        [
            "pwsh",
            "-NoProfile",
            "-File",
            str(ROOT / "scripts" / "Check-Privacy.ps1"),
            "-Paths",
            sentinel,
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2
    assert sentinel not in result.stdout + result.stderr
    assert "details omitted" in result.stderr
