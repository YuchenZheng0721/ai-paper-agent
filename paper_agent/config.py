from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class Config:
    path: Path
    data: dict[str, Any]

    @property
    def workspace(self) -> Path:
        raw = self.data.get("agent", {}).get("workspace", "runs")
        path = Path(raw)
        if not path.is_absolute():
            path = self.path.parent / path
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def db_path(self) -> Path:
        return self.workspace / "papers.sqlite"

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def env(self, dotted: str, default: str = "") -> str:
        env_name = self.get(dotted)
        return os.environ.get(env_name, default) if env_name else default


def load_config(path: str | Path) -> Config:
    config_path = Path(path).resolve()
    with config_path.open("rb") as handle:
        data = tomllib.load(handle)
    return Config(path=config_path, data=data)
