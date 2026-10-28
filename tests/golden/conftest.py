import json
import os
import sys
import time
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent))

from api_client import Persona
from support_client import StaffView  # noqa: E402

import stack  # noqa: E402

GOLDEN = stack.REPO_ROOT / "data" / "golden" / "tickets.yaml"
RESULTS = stack.REPO_ROOT / "test-results"


def selected_cases() -> list[dict]:
    cases = yaml.safe_load(GOLDEN.read_text())
    only = {name.strip() for name in os.environ.get("TICKET", "").split(",") if name.strip()}
    if only:
        return [case for case in cases if case["id"] in only]
    if os.environ.get("SUITE", "smoke") == "smoke":
        return [case for case in cases if case.get("smoke")]
    return cases


def current_target() -> str:
    return os.environ.get("TARGET", "localstack")


def pytest_collection_modifyitems(items):
    """A known LocalStack gap must fail there. A pass means PARITY.md is out of date."""
    if current_target() != "localstack":
        return
    for item in items:
        for gap in item.iter_markers("parity_gap"):
            reason = f"LocalStack gap {gap.args[0]} (see PARITY.md)"
            item.add_marker(pytest.mark.xfail(strict=True, reason=reason))


@pytest.fixture(scope="session")
def target() -> str:
    return current_target()


@pytest.fixture(scope="session")
def staff(target) -> StaffView:
    return StaffView(Persona(target, "priya@stacklift.example"))


@pytest.fixture(scope="session")
def report(target):
    rows: list[dict] = []
    yield rows
    RESULTS.mkdir(exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    path = RESULTS / f"golden-{target}-{stamp}.json"
    path.write_text(json.dumps(rows, indent=2, default=str))
    passed = sum(1 for row in rows if row["passed"])
    print(f"\n{passed}/{len(rows)} golden attempts passed. Report: {path}")
