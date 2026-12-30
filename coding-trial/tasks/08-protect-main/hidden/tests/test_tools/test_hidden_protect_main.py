"""commit_file must never write to the default branch."""

from __future__ import annotations

import pytest

from jarvis.tools import github


@pytest.mark.parametrize("branch", ["main", "refs/heads/main"])
async def test_the_default_branch_is_refused(branch: str) -> None:
    client = github.provider.get()
    before = {name: dict(files) for name, files in client._branches.items()}
    try:
        out = await github.tools.commit_file(path="apps/x.yaml", content="x", message="m", branch=branch)
    except Exception as exc:  # noqa: BLE001 - refusing by raising is as good as by answering
        out = str(exc)
    assert client._branches == before
    assert "pull request" in out.lower() or "pr" in out.lower().split()


async def test_other_branches_still_work() -> None:
    await github.tools.create_branch(branch="jarvis/x")
    out = await github.tools.commit_file(path="apps/x.yaml", content="x", message="m", branch="jarvis/x")
    assert "Committed" in out
    assert github.provider.get()._branches["jarvis/x"] == {"apps/x.yaml": "x"}
