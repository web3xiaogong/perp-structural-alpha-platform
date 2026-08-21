from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def resolve_data_root(root: str | Path | None = None, require_writable: bool = True) -> Path:
    resolved = Path(root or os.environ.get("CRYPTO_RESEARCH_DATA_ROOT", r"E:\CryptoResearchDataLake"))
    if not resolved.is_absolute():
        raise RuntimeError(f"data root must be absolute: {resolved}")
    if not resolved.exists():
        raise RuntimeError(f"data root does not exist: {resolved}")
    if require_writable:
        probe = resolved / "_work" / "perp_structural_alpha" / ".write_probe"
        probe.parent.mkdir(parents=True, exist_ok=True)
        try:
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
        except OSError as exc:
            raise RuntimeError(f"data root is not writable: {resolved}") from exc
    return resolved


@dataclass(frozen=True)
class StoragePaths:
    root: Path
    slug: str = "perp_structural_alpha"

    @classmethod
    def resolve(cls, root: str | Path | None = None) -> "StoragePaths":
        return cls(resolve_data_root(root))

    @property
    def bronze(self) -> Path:
        return self.root / "bronze" / self.slug

    @property
    def normalized(self) -> Path:
        return self.root / "normalized" / self.slug

    @property
    def gold(self) -> Path:
        return self.root / "gold" / self.slug

    @property
    def health(self) -> Path:
        return self.root / "health" / self.slug

    @property
    def work(self) -> Path:
        return self.root / "_work" / self.slug

    def ensure(self) -> None:
        for path in (self.bronze, self.normalized, self.gold, self.health, self.work):
            path.mkdir(parents=True, exist_ok=True)

