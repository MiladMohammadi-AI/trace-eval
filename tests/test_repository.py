"""The YAML files that GitHub and Docker read must parse."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
FILES = [*ROOT.glob(".github/**/*.yml"), ROOT / "docker-compose.yml", ROOT / "collectors" / "collector.yaml"]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_yaml_parses(path: Path) -> None:
    assert isinstance(yaml.safe_load(path.read_text(encoding="utf-8")), dict)
