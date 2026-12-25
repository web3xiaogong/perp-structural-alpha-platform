from __future__ import annotations

import json
from pathlib import Path


class SessionManifestWriter:
    def __init__(self, path: Path) -> None:
        self.path = path

    def write(self, manifest: dict) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(manifest, sort_keys=True, default=str, indent=2), encoding="utf-8")
        tmp.replace(self.path)
        return self.path

