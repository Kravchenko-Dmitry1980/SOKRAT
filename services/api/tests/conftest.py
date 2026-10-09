import os

import pytest


@pytest.fixture(autouse=True)
def isolate_project_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep host-level configuration from changing test defaults."""
    for key in tuple(os.environ):
        if key.startswith(("SOKRAT_", "POLZA_")):
            monkeypatch.delenv(key, raising=False)
