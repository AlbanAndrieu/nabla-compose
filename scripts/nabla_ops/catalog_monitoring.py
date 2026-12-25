"""Project monitoring intent from native Gatus and Prometheus configuration.

No endpoint URLs, credentials or samples enter the catalogue capability view.
Prometheus __tmp labels are removed before scraping; only the generator uses
them to associate the job with one or more exact Backstage service IDs.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
import re
from typing import Any

import yaml


def project_monitoring_capabilities(entities: list[dict[str, Any]], root: Path) -> None:
    gatus = root / "config/monitoring/gatus-endpoints.yml"
    prometheus = root / "apps/prometheus/prometheus.yml"
    if not gatus.is_file() or not prometheus.is_file():
        # Partial fixture or an older producer: absence is not a declaration.
        return
    by_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for entity in entities:
        if entity["kind"] in {"Component", "Resource", "API"}:
            by_id[entity["metadata"]["name"]].append(entity)

    def entity_for(service_id: str) -> dict[str, Any]:
        matches = by_id.get(service_id, [])
        if len(matches) != 1:
            raise ValueError(f"unknown or ambiguous monitoring service ID: {service_id}")
        return matches[0]

    for matches in by_id.values():
        for entity in matches:
            extension = entity.setdefault("x-nabla", {})
            if "telemetry" in extension:
                raise ValueError(f"telemetry is generated, not authored: {entity['entityRef']}")
            extension["telemetry"] = {"gatusMonitorIds": [], "prometheusJobs": []}

    _project_gatus(gatus, entity_for)
    _project_prometheus(prometheus, entity_for)
    _normalize(by_id)


def _project_gatus(gatus: Path, entity_for: Callable[[str], dict[str, Any]]) -> None:
    endpoints = yaml.safe_load(gatus.read_text(encoding="utf-8"))["endpoints"]
    for endpoint in endpoints:
        labels = endpoint["extra-labels"]
        entity = entity_for(labels["nabla_service_id"])
        # Same active filter as the Gatus consumer generator.
        if entity["metadata"].get("labels", {}).get("albandrieu.com/operational-state", "active") != "active":
            continue
        entity["x-nabla"]["telemetry"]["gatusMonitorIds"].append(labels["nabla_monitor_id"])


def _project_prometheus(prometheus: Path, entity_for: Callable[[str], dict[str, Any]]) -> None:
    jobs_seen: set[str] = set()
    for path in [prometheus, *sorted(prometheus.parent.joinpath("scrape").glob("*.scrape.yml"))]:
        for job in yaml.safe_load(path.read_text(encoding="utf-8"))["scrape_configs"]:
            name = job["job_name"]
            if not isinstance(name, str) or re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", name) is None:
                raise ValueError("invalid Prometheus job identity")
            if name in jobs_seen:
                raise ValueError(f"duplicate active Prometheus job: {name}")
            jobs_seen.add(name)
            # No inference from job names, URL or the display label.
            for target in job.get("static_configs", []):
                labels = target.get("labels", {})
                ids = labels.get("__tmp_nabla_service_ids")
                if not isinstance(ids, str) or not ids.strip():
                    raise ValueError(f"Prometheus job missing explicit catalogue identity: {name}")
                for service_id in ids.split(","):
                    entity_for(service_id.strip())["x-nabla"]["telemetry"]["prometheusJobs"].append(name)


def _normalize(by_id: dict[str, list[dict[str, Any]]]) -> None:
    for matches in by_id.values():
        for entity in matches:
            telemetry = entity["x-nabla"]["telemetry"]
            for field, values in telemetry.items():
                telemetry[field] = sorted(set(values))
