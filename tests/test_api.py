from fastapi.testclient import TestClient

from app.main import app
from app.models.schemas import CaseResult
from app.utils.storage import read_case, write_case


def test_post_analyze_creates_case_and_background_task_updates_status(monkeypatch, tmp_path):
    from app.utils import config

    monkeypatch.setattr(config, "STORAGE_ROOT", tmp_path / "cases")

    def fake_analysis(case_id, image_path):
        case = read_case(case_id)
        case.status = "completed"
        write_case(case)

    monkeypatch.setattr("app.routes.analyze.run_case_analysis", fake_analysis)
    client = TestClient(app)

    response = client.post(
        "/analyze",
        files={"disk_image": ("sample.img", b"fake-image", "application/octet-stream")},
    )

    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "queued"

    results = client.get(f"/results/{payload['case_id']}")
    assert results.status_code == 200
    assert results.json()["status"] == "completed"


def test_get_results_returns_404_for_unknown_case(monkeypatch, tmp_path):
    from app.utils import config

    monkeypatch.setattr(config, "STORAGE_ROOT", tmp_path / "cases")
    client = TestClient(app)
    response = client.get("/results/does-not-exist")
    assert response.status_code == 404


def test_post_analyze_rejects_unsupported_extensions(monkeypatch, tmp_path):
    from app.utils import config

    monkeypatch.setattr(config, "STORAGE_ROOT", tmp_path / "cases")
    client = TestClient(app)
    response = client.post(
        "/analyze",
        files={"disk_image": ("sample.e01", b"fake-image", "application/octet-stream")},
    )
    assert response.status_code == 400


def test_get_report_returns_plain_text_report(monkeypatch, tmp_path):
    from app.utils import config

    monkeypatch.setattr(config, "STORAGE_ROOT", tmp_path / "cases")
    case = CaseResult(
        case_id="reportcase",
        status="completed",
        submitted_at="2026-04-16T10:00:00Z",
        image_name="sample.img",
        image_path="sample.img",
        wifi_networks=["Home_WiFi"],
    )
    write_case(case)

    client = TestClient(app)
    response = client.get("/results/reportcase/report")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "NETWORK FORENSICS REPORT" in response.text
    assert "Home_WiFi" in response.text
