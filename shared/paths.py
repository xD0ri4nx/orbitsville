"""Persistent state, cache, and atomic inter-pane snapshots."""

import json
import os
import tempfile
import time
from pathlib import Path


def data_dir(variable, default):
    root = Path(os.environ.get(variable) or Path.home() / default)
    path = root / "orbitsville"
    path.mkdir(parents=True, exist_ok=True)
    return path


def state_dir():
    return data_dir("XDG_STATE_HOME", ".local/state")


def cache_dir():
    return data_dir("XDG_CACHE_HOME", ".cache")


def snapshot_path(name):
    runtime = os.environ.get("ORB_RUNTIME")
    return (Path(runtime) if runtime else cache_dir()) / name


def write_json(path, data):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, allow_nan=False)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def publish(name, **data):
    write_json(snapshot_path(name), {"updated": time.time(), **data})


def read_snapshot(name, max_age, directory=None):
    try:
        path = directory / name if directory is not None else snapshot_path(name)
        data = json.loads(path.read_text(encoding="utf-8"))
        if 0 <= time.time() - data["updated"] <= max_age:
            return data
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return {"error": "WAITING FOR LIVE DATA"}
