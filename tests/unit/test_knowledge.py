from pathlib import Path

import pytest

from stacklift.tools.args import ToolArgs
from stacklift.tools.knowledge import PolicyIndex, chunk_markdown, search_policies

POLICIES = Path(__file__).parents[2] / "data" / "policies"


def test_chunks_markdown_at_second_level_headings():
    chunks = chunk_markdown("doc.md", "# Title\nintro\n## First\none\n## Second\ntwo\n")
    assert [(c.title, c.section, c.text) for c in chunks] == [
        ("Title", "Overview", "intro"),
        ("Title", "First", "one"),
        ("Title", "Second", "two"),
    ]


@pytest.fixture(scope="module")
def index():
    chunks = []
    for path in sorted(POLICIES.glob("*.md")):
        chunks.extend(chunk_markdown(path.name, path.read_text()))
    return PolicyIndex(chunks)


@pytest.mark.parametrize(
    ("query", "doc_id"),
    [
        ("how long is the warranty on electronics", "warranty.md"),
        ("return window days to send an item back", "returns.md"),
        ("seller did not respond buyer guarantee claim", "buyer-guarantee.md"),
        ("when will my refund reach my card", "refunds.md"),
        ("shipping times and delivery carriers", "shipping.md"),
        ("someone logged into my account", "account-security.md"),
    ],
)
def test_finds_the_expected_policy(index, query, doc_id):
    assert index.search(query, 1)[0].doc_id == doc_id


def test_search_tool_reports_no_match(index):
    result = search_policies(index, ToolArgs({"query": "zzzz qqqq"}))
    assert result.data == {"results": []}
    assert "Do not guess" in result.message_for_agent
