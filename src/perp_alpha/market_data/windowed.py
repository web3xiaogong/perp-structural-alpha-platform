from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from perp_alpha.domain.enums import Venue
from perp_alpha.domain.models import utc_now_ms
from perp_alpha.storage.paths import StoragePaths, resolve_data_root


DEFAULT_CONTINUOUS_DATASETS = (
    "bbo",
    "l2",
    "trades",
    "mark_index",
    "funding",
    "open_interest",
    "fees",
    "instrument_metadata",
)


@dataclass(frozen=True)
class ContinuousReplayReport:
    """Retention and normalized-record replay result for one dataset slug."""

    root: str
    slug: str
    manifest_count: int
    quality_report_count: int
    record_files: int
    records: int
    malformed_records: int
    sequence_gaps: int
    missing_files: tuple[str, ...]
    missing_sources: tuple[str, ...]
    path_violations: tuple[str, ...]
    timestamp_violations: tuple[str, ...]
    window_health_failures: tuple[str, ...]
    first_ts_receive: int | None
    last_ts_receive: int | None

    @property
    def healthy(self) -> bool:
        return self.retention_healthy and self.replay_healthy

    @property
    def retention_healthy(self) -> bool:
        return (
            self.manifest_count > 0
            and self.quality_report_count == self.manifest_count
            and not self.missing_files
            and not self.path_violations
            and not self.timestamp_violations
        )

    @property
    def replay_healthy(self) -> bool:
        return (
            self.record_files > 0
            and self.records > 0
            and self.malformed_records == 0
            and self.sequence_gaps == 0
            and not self.missing_sources
            and not self.window_health_failures
        )


def collect_nautilus_windows(
    data_root: str | Path,
    *,
    window_s: float,
    windows: int,
    slug: str,
    interval_s: float = 0.0,
) -> dict[str, Any]:
    """Run bounded native windows sequentially and verify their retained data."""

    if windows <= 0:
        raise ValueError("windows must be positive")
    if window_s <= 0:
        raise ValueError("window_s must be positive")
    if interval_s < 0:
        raise ValueError("interval_s cannot be negative")

    root = resolve_data_root(data_root)
    # Import lazily so importing the retention/replay verifier does not require
    # the optional Nautilus wheel.
    from .nautilus_runtime import NautilusContinuousRuntime

    started = utc_now_ms()
    windows_report: list[dict[str, Any]] = []
    for index in range(windows):
        manifest = NautilusContinuousRuntime(root, window_s=window_s, slug=slug).run()
        windows_report.append(
            {
                "index": index + 1,
                "session_id": manifest.get("session_id"),
                "health_ready": manifest.get("health_ready", False),
                "quality_report_path": manifest.get("quality_report_path"),
                "manifest_path": str(StoragePaths(root, slug).health / "manifests" / f"continuous-{manifest['started_at']}.json"),
                "source_counts": manifest.get("source_counts", {}),
                "sequence_gaps": manifest.get("sequence_gaps", 0),
                "unknown_health_records": manifest.get("unknown_health_records", 0),
            }
        )
        if index + 1 < windows and interval_s:
            time.sleep(interval_s)

    replay = verify_continuous_retention(root, slug=slug)
    report = {
        "schema": "perp-alpha-multi-window-report-v1",
        "started_at": started,
        "finished_at": utc_now_ms(),
        "resolved_data_root": str(root),
        "slug": slug,
        "window_s": window_s,
        "windows_requested": windows,
        "windows_completed": len(windows_report),
        "windows": windows_report,
        "replay": replay_to_dict(replay),
        "research_only": True,
        "orders_submitted": False,
        "status": "PASS" if len(windows_report) == windows and replay.healthy and all(item["health_ready"] for item in windows_report) else "BLOCKED",
    }
    report_path = StoragePaths(root, slug).health / "reports" / f"multi-window-{started}.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    report["report_path"] = str(report_path)
    return report


def verify_continuous_retention(
    data_root: str | Path,
    *,
    slug: str,
    expected_venues: Iterable[Venue | str] = (Venue.LIGHTER, Venue.BINANCE, Venue.HYPERLIQUID),
    expected_datasets: Iterable[str] = DEFAULT_CONTINUOUS_DATASETS,
) -> ContinuousReplayReport:
    """Verify retained manifests/files and replay normalized records fail-closed."""

    root = resolve_data_root(data_root).resolve()
    paths = StoragePaths(root, slug)
    health_root = paths.health.resolve()
    normalized_root = paths.normalized.resolve()
    manifests = sorted(health_root.glob("manifests/continuous-*.json"))
    quality_count = 0
    missing_files: list[str] = []
    path_violations: list[str] = []
    timestamp_violations: list[str] = []
    window_health_failures: list[str] = []

    for manifest_path in manifests:
        try:
            manifest = _read_json(manifest_path)
        except (OSError, json.JSONDecodeError) as exc:
            window_health_failures.append(f"manifest:{manifest_path}:{type(exc).__name__}")
            continue
        if manifest.get("resolved_data_root") != str(root):
            path_violations.append(str(manifest_path))
        if not manifest.get("research_only", False) or manifest.get("orders_submitted", True):
            window_health_failures.append(f"unsafe_manifest:{manifest_path}")
        if not manifest.get("health_ready", False):
            window_health_failures.append(f"unhealthy_window:{manifest_path}")
        quality_path = Path(str(manifest.get("quality_report_path", "")))
        if not quality_path.is_absolute():
            quality_path = root / quality_path
        try:
            quality = _read_json(quality_path)
            quality_count += 1
            if quality.get("health_ready") is not True:
                window_health_failures.append(f"unhealthy_quality:{quality_path}")
        except (OSError, json.JSONDecodeError):
            missing_files.append(str(quality_path))

    # Use a recursive scan to catch every venue/dataset/date partition.
    record_files = sorted(normalized_root.glob("**/records.jsonl"))
    counts: dict[tuple[str, str], int] = {}
    observed_sources: set[str] = set()
    malformed = 0
    gaps = 0
    first_ts: int | None = None
    last_ts: int | None = None
    previous: dict[tuple[str, str, str, str | None], int] = {}

    for record_path in record_files:
        try:
            relative = record_path.resolve().relative_to(normalized_root)
        except ValueError:
            path_violations.append(str(record_path))
            continue
        parts = relative.parts
        if len(parts) < 4:
            path_violations.append(str(record_path))
            continue
        path_venue, path_dataset = parts[0], parts[1]
        if record_path.resolve().is_relative_to(root) is False:
            path_violations.append(str(record_path))
        try:
            partition_date = parts[2].removeprefix("date=")
            with record_path.open("r", encoding="utf-8") as handle:
                for line_no, line in enumerate(handle, start=1):
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                        _validate_record(row, path_venue, path_dataset, partition_date)
                    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                        malformed += 1
                        timestamp_violations.append(f"{record_path}:{line_no}:{type(exc).__name__}:{exc}")
                        continue
                    records_ts = int(row["ts_receive"])
                    first_ts = records_ts if first_ts is None else min(first_ts, records_ts)
                    last_ts = records_ts if last_ts is None else max(last_ts, records_ts)
                    source_key = f"{row['venue']}:{row['dataset']}:{row['symbol']}"
                    observed_sources.add(source_key)
                    counts[(str(row["venue"]), str(row["dataset"]))] = counts.get((str(row["venue"]), str(row["dataset"])), 0) + 1
                    if row.get("sequence_required") and row.get("sequence") is not None:
                        sequence = int(row["sequence"])
                        sequence_key = (str(row["venue"]), str(row["dataset"]), str(row["symbol"]), row.get("session_id"))
                        prior = previous.get(sequence_key)
                        expected_prior = row.get("previous_sequence")
                        if prior is not None and ((expected_prior is not None and int(expected_prior) != prior) or (expected_prior is None and sequence != prior + 1)):
                            gaps += 1
                        previous[sequence_key] = sequence
        except OSError as exc:
            missing_files.append(f"{record_path}:{type(exc).__name__}")

    expected_venue_names = tuple(sorted(str(item.value if isinstance(item, Venue) else item) for item in expected_venues))
    expected_dataset_names = tuple(sorted(str(item) for item in expected_datasets))
    missing_sources = sorted(
        f"{venue}:{dataset}"
        for venue in expected_venue_names
        for dataset in expected_dataset_names
        if counts.get((venue, dataset), 0) == 0
    )
    return ContinuousReplayReport(
        root=str(root),
        slug=slug,
        manifest_count=len(manifests),
        quality_report_count=quality_count,
        record_files=len(record_files),
        records=sum(counts.values()),
        malformed_records=malformed,
        sequence_gaps=gaps,
        missing_files=tuple(sorted(set(missing_files))),
        missing_sources=tuple(missing_sources),
        path_violations=tuple(sorted(set(path_violations))),
        timestamp_violations=tuple(timestamp_violations),
        window_health_failures=tuple(sorted(set(window_health_failures))),
        first_ts_receive=first_ts,
        last_ts_receive=last_ts,
    )


def replay_to_dict(report: ContinuousReplayReport) -> dict[str, Any]:
    payload = dict(report.__dict__)
    payload["retention_status"] = "PASS" if report.retention_healthy else "BLOCKED"
    payload["replay_status"] = "PASS" if report.replay_healthy else "BLOCKED"
    payload["healthy"] = report.healthy
    return payload


def _read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise TypeError("expected JSON object")
    return value


def _validate_record(row: Mapping[str, Any], path_venue: str, path_dataset: str, partition_date: str) -> None:
    if row.get("schema") != "perp-alpha-dataset-record-v1":
        raise ValueError("schema mismatch")
    if str(row["venue"]) != path_venue or str(row["dataset"]) != path_dataset:
        raise ValueError("path/record source mismatch")
    if not row.get("session_id") or not row.get("symbol"):
        raise ValueError("missing session_id or symbol")
    ts_receive = int(row["ts_receive"])
    expected_date = datetime.fromtimestamp(ts_receive / 1000, tz=timezone.utc).date().isoformat()
    if partition_date != expected_date:
        raise ValueError(f"date partition mismatch: expected {expected_date}")
