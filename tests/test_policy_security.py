from pathlib import Path

import pytest

from sydrel.policy.schema import ReliabilityPolicy


def test_policy_text_parser_accepts_valid_yaml():
    policy = ReliabilityPolicy.from_yaml_text("name: secure-policy")
    assert policy.name == "secure-policy"


def test_policy_text_parser_never_reads_files(tmp_path, monkeypatch):
    policy_file = tmp_path / "private-policy.yaml"
    policy_file.write_text("name: private-policy", encoding="utf-8")

    def forbidden_read(*args, **kwargs):
        raise AssertionError("Unexpected filesystem access")

    monkeypatch.setattr(Path, "read_text", forbidden_read)
    monkeypatch.setattr(Path, "exists", forbidden_read)

    with pytest.raises(ValueError):
        ReliabilityPolicy.from_yaml_text(str(policy_file))


def test_trusted_policy_file_loading_preserved(tmp_path):
    policy_file = tmp_path / "policy.yaml"
    policy_file.write_text("name: local-policy", encoding="utf-8")

    policy = ReliabilityPolicy.from_yaml(policy_file)
    assert policy.name == "local-policy"
