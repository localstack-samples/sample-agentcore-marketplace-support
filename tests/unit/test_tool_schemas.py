import json
from pathlib import Path

import pytest

from stacklift.tools.catalog import KNOWLEDGE_TOOL, TOOLS

SCHEMAS = Path(__file__).parents[2] / "infra" / "modules" / "tools" / "schemas"


def schema_tools() -> dict[str, tuple[str, dict]]:
    found = {}
    for path in SCHEMAS.glob("*.json"):
        for tool in json.loads(path.read_text()):
            found[tool["name"]] = (path.stem, tool["inputSchema"])
    return found


def test_every_catalogue_tool_has_a_schema_in_its_target():
    found = schema_tools()
    assert set(found) == set(TOOLS) | {KNOWLEDGE_TOOL}
    for name, tool in TOOLS.items():
        assert found[name][0] == tool.target


@pytest.mark.parametrize("name", sorted(schema_tools()))
def test_every_tool_requires_the_ticket_id(name):
    schema = schema_tools()[name][1]
    assert "ticket_id" in schema["required"]
    assert set(schema["required"]) <= set(schema["properties"])
