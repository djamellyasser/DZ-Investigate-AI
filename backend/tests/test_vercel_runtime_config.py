from pathlib import Path

from app.core.config import project_root


def test_vercel_runtime_configuration_mirrors_repository_config():
    root = Path(__file__).resolve().parents[2]
    for name in ("alert_rules.yaml", "investigation_tools.yaml", "investigation_agents.json",
                 "regulatory_rag.yaml", "regulatory_sources.yaml"):
        assert (root / "backend" / "configs" / name).read_bytes() == (root / "configs" / name).read_bytes()


def test_runtime_root_resolves_project_root_and_backend_root(tmp_path):
    repository = tmp_path / "repository"
    (repository / "backend" / "app" / "core").mkdir(parents=True)
    (repository / "configs").mkdir()
    local_module = repository / "backend" / "app" / "core" / "config.py"
    assert project_root(local_module) == repository

    deployed = tmp_path / "function-root"
    (deployed / "app" / "core").mkdir(parents=True)
    (deployed / "configs").mkdir()
    deployed_module = deployed / "app" / "core" / "config.py"
    assert project_root(deployed_module) == deployed
