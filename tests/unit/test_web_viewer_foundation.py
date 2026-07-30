from pathlib import Path


ROOT = Path(__file__).resolve().parents[2] / "web_viewer"


def test_viewer_uses_artifact_ids_and_same_origin_api_only():
    api = (ROOT / "src/api.ts").read_text(encoding="utf-8")
    main = (ROOT / "src/main.ts").read_text(encoding="utf-8")
    viewer = (ROOT / "src/viewer.ts").read_text(encoding="utf-8")
    assert "^art_[a-f0-9]{32}$" in api
    assert "/api/v1/artifacts/${safe}/download" in api
    assert "http://" not in api and "https://" not in api
    assert "location.pathname" in main
    assert "location.search" not in main
    assert "Unsafe model URL" in viewer
    assert "OrbitControls" in viewer
    assert "Box3" in viewer


def test_viewer_does_not_execute_model_metadata():
    sources = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (ROOT / "src").glob("*.ts")
    )
    assert "eval(" not in sources
    assert "new Function" not in sources
    assert "innerHTML" not in sources
    assert "textContent" in sources
