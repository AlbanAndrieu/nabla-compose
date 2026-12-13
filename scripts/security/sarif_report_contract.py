"""Shared SARIF run identity and structural checks; full schema validation is separate."""
from __future__ import annotations


def validate_runs(document: object, tool: str) -> None:
    if not isinstance(document, dict) or document.get("version") != "2.1.0":
        raise ValueError("invalid SARIF version")
    runs = document.get("runs")
    if not isinstance(runs, list) or not runs:
        raise ValueError("missing SARIF runs")
    for run in runs:
        if not isinstance(run, dict):
            raise ValueError("invalid SARIF run")
        component = run.get("tool")
        driver = component.get("driver") if isinstance(component, dict) else None
        if not isinstance(driver, dict) or driver.get("name") != tool:
            raise ValueError("unexpected SARIF tool")
        results = run.get("results")
        if not isinstance(results, list) or any(not isinstance(item, dict) for item in results):
            raise ValueError("missing or malformed SARIF results")
        if "invocations" in run:
            invocations = run["invocations"]
            if not isinstance(invocations, list) or not invocations or any(
                not isinstance(item, dict) or item.get("executionSuccessful") is not True
                for item in invocations
            ):
                raise ValueError("incomplete SARIF invocation")
