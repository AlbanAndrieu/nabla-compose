"""Contrat du bypass administrateur des rulesets « Protect master »."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "terraform/github/main.tofu").read_text(encoding="utf-8")
TERRAGRUNT = (ROOT / "infrastructure/github/terragrunt.hcl").read_text(encoding="utf-8")


def test_admin_bypass_only_applies_to_pull_request_merges() -> None:
    block = MAIN.split('actor_type  = "RepositoryRole"', 1)[1].split("}", 1)[0]

    # Le mode pull_request garde le push direct sur master interdit.
    assert 'bypass_mode = "pull_request"' in block
    assert '"always"' not in block


def test_admin_bypass_is_limited_to_listed_repositories() -> None:
    assert "contains(var.admin_merge_bypass_repositories, each.key)" in MAIN
    listed = re.search(r"admin_merge_bypass_repositories = \[(.*?)\]", TERRAGRUNT, re.S)

    assert listed is not None
    assert set(re.findall(r'"([^"]+)"', listed.group(1))) == {
        "ansible-workstation",
        "fastapi-sample",
        "nabla-compose",
        "nabla-openclaw",
        "nabla-site-alban",
        "nabla-site-bababou",
    }
