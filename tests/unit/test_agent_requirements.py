import subprocess
from pathlib import Path

REQUIREMENTS = Path(__file__).parents[2] / "agent" / "requirements.txt"


def test_agent_requirements_match_the_lock_file():
    exported = subprocess.run(
        [
            "uv",
            "export",
            "--frozen",
            "--package",
            "support-agent",
            "--no-dev",
            "--no-hashes",
            "--no-emit-workspace",
            "--no-header",
            "--quiet",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert exported == REQUIREMENTS.read_text(), "run `make agent-requirements`"
