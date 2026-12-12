"""Default data directories: network volume if mounted, else local /workspace."""
from __future__ import annotations

import os
from pathlib import Path


def base() -> Path:
    if os.environ.get("DATA_ROOT"):
        return Path(os.environ["DATA_ROOT"])
    if Path("/runpod-volume").is_dir():
        return Path("/runpod-volume")
    return Path("/workspace")


def path(subdir: str, env_name: str) -> str:
    if os.environ.get(env_name):
        return os.environ[env_name]
    return str(base() / subdir)
