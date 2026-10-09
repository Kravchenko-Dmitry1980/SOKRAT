"""CLI entry-point contract for the first administrator."""

import subprocess
import sys

from sokrat.config import PROJECT_ROOT


def test_create_admin_cli_has_no_password_argument_and_documents_interactive_entry() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "sokrat.cli", "create-admin", "--help"],
        cwd=PROJECT_ROOT / "services" / "api",
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )

    assert result.returncode == 0
    assert "--password" not in result.stdout
    assert "requested interactively" in result.stdout.casefold()
