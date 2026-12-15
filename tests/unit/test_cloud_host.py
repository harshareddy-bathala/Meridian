"""The cloud host is built from files, and opens nothing (D-129, Stage 36).

Read from ``deploy/cloud/aws/`` as text and YAML; nothing here calls AWS. The
host itself is checked by ``verify_public_surface.py`` once it runs. This pins
that the files describing it still say what the runbook claims: no inbound
rule, a token-only metadata service, a database volume kept on termination, no
secret in user data, and timers that point where cloud-init puts the checkout.

Marked as a unit test by living in ``tests/unit``: reads files, runs nothing.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
AWS = ROOT / "deploy" / "cloud" / "aws"
SYSTEMD = ROOT / "deploy" / "systemd"

PACKAGES = {
    "ca-certificates",
    "git",
    "python3",
    "docker-ce",
    "docker-ce-cli",
    "containerd.io",
    "docker-compose-plugin",
}
"""What the host installs: Docker, and what the checkout and its tools need."""


def _cloud_init() -> dict[str, Any]:
    text = (AWS / "cloud-init.yaml").read_text()
    # cloud-init ignores user data that does not open with its header.
    assert text.startswith("#cloud-config\n")
    loaded = yaml.safe_load(text)
    assert isinstance(loaded, dict)
    return loaded


def _runbook() -> str:
    return (AWS / "README.md").read_text()


def _commands(config: dict[str, Any]) -> list[str]:
    steps = config["runcmd"]
    return [" ".join(step) if isinstance(step, list) else step for step in steps]


def test_the_host_installs_only_what_the_runbook_names() -> None:
    assert set(_cloud_init()["packages"]) == PACKAGES


def test_user_data_carries_no_secret_and_starts_nothing() -> None:
    """User data is readable from the instance's metadata service, so secrets
    are written by hand after sign-in, and the stack is started then too."""
    config = _cloud_init()
    assert "write_files" not in config
    for command in _commands(config):
        assert "compose" not in command
        assert "secret" not in command
        assert "token" not in command


def test_the_timers_point_where_cloud_init_puts_the_checkout() -> None:
    config = _cloud_init()
    clone = next(c for c in _commands(config) if c.startswith("git clone"))
    checkout = clone.split()[-1]
    accounts = {user["name"] for user in config["users"] if isinstance(user, dict)}
    units = sorted(SYSTEMD.glob("meridian-*.service"))
    assert units, "cloud-init copies units that must exist"
    for unit in units:
        text = unit.read_text()
        assert f"WorkingDirectory={checkout}\n" in text, unit.name
        user = re.search(r"^User=(\S+)$", text, re.MULTILINE)
        assert user is not None and user.group(1) in accounts, unit.name


def test_the_account_runs_docker_and_cannot_sign_in() -> None:
    (account,) = [u for u in _cloud_init()["users"] if isinstance(u, dict)]
    assert account["groups"] == ["docker"]
    assert account["lock_passwd"] is True
    assert "ssh_authorized_keys" not in account


def test_no_inbound_rule_is_ever_added() -> None:
    runbook = _runbook()
    assert "create-security-group" in runbook
    assert "authorize-security-group-ingress" not in runbook
    assert "key-name" not in runbook, "the shell is Session Manager, never an SSH key"


def test_the_instance_requires_metadata_tokens_and_keeps_its_volume() -> None:
    runbook = _runbook()
    assert "HttpTokens=required" in runbook
    assert "HttpPutResponseHopLimit=1" in runbook, "containers must not reach the role"
    assert '"Encrypted":true' in runbook
    assert '"DeleteOnTermination":false' in runbook
    assert "--disable-api-termination" in runbook
    assert "--user-data file://deploy/cloud/aws/cloud-init.yaml" in runbook


def test_only_ec2_may_assume_the_role() -> None:
    policy = json.loads((AWS / "ec2-trust.json").read_text())
    (statement,) = policy["Statement"]
    assert statement["Principal"] == {"Service": "ec2.amazonaws.com"}
    assert statement["Action"] == "sts:AssumeRole"
    assert "AmazonSSMManagedInstanceCore" in _runbook()


def test_no_amount_is_written_down() -> None:
    """The budget's limit is set when the alert is created, never recorded here."""
    assert not re.search(r"\$\s?\d|\d+\s?(USD|dollars)", _runbook())


def test_the_offsite_role_may_write_the_bucket_but_never_read_or_delete_it() -> None:
    """A compromised host must not be able to destroy the history it copies."""
    policy = json.loads((AWS / "offsite-policy.json").read_text())
    actions = {statement["Action"] for statement in policy["Statement"]}
    assert actions == {"s3:ListBucket", "s3:PutObject"}
    assert all(statement["Effect"] == "Allow" for statement in policy["Statement"])


def test_the_offsite_copy_runs_after_the_backup_from_a_pinned_image() -> None:
    unit = (AWS / "meridian-offsite.service").read_text()
    images = re.findall(r"amazon/aws-cli:\S+", unit)
    assert len(images) == 2
    assert all(re.search(r"@sha256:[0-9a-f]{64}$", image) for image in images)
    assert "After=docker.service meridian-backup.service" in unit
    assert "--network host" in unit, "only the host's network reaches the role"
    assert ":ro" in unit and "--delete" not in unit
    assert "EnvironmentFile=/etc/meridian/offsite.env" in unit
    assert "Persistent=true" in (AWS / "meridian-offsite.timer").read_text()


def test_offsite_copies_age_out() -> None:
    (rule,) = json.loads((AWS / "offsite-lifecycle.json").read_text())["Rules"]
    assert rule["Status"] == "Enabled"
    assert rule["Expiration"]["Days"] >= 180, "at least the six monthly dumps"
    assert rule["NoncurrentVersionExpiration"]["NoncurrentDays"] > 0


def test_the_long_run_copy_leaves_before_the_deadline_from_the_same_image() -> None:
    script = (AWS / "long-run-copy.sh").read_text()
    offsite = (AWS / "meridian-offsite.service").read_text()
    (image,) = set(re.findall(r"amazon/aws-cli:\S+@sha256:[0-9a-f]{64}", script))
    assert image in offsite, "one pinned CLI for every copy off the host"
    assert "/etc/meridian-long-run-deadline" in script, "stops waiting in time"
    assert "s3 cp" in script and "rm" not in re.findall(r"s3 (\w+)", script)
    assert "long-run/$id/" in script, "keyed by instance, so no upload replaces another"
    unit = (AWS / "meridian-long-run-copy.service").read_text()
    assert "ExecStart=/usr/local/sbin/meridian-long-run-copy" in unit
    assert "EnvironmentFile=/etc/meridian/long-run-copy.env" in unit
    assert "meridian-long-run-copy.service" in (AWS / "README.md").read_text()
