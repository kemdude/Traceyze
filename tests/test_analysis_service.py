from pathlib import Path

from app.models.schemas import CaseResult
from app.services.analysis_service import run_case_analysis
from app.utils.helpers import current_timestamp
from app.utils.storage import read_case, write_case


def _seed_case(case_id: str, image_path: Path) -> None:
    write_case(
        CaseResult(
            case_id=case_id,
            status="queued",
            submitted_at=current_timestamp(),
            image_name=image_path.name,
            image_path=str(image_path),
        )
    )


def test_analysis_service_marks_case_failed_when_dependencies_are_missing(monkeypatch, tmp_path):
    from app.utils import config

    monkeypatch.setattr(config, "STORAGE_ROOT", tmp_path / "cases")
    image_path = tmp_path / "sample.img"
    image_path.write_bytes(b"img")
    _seed_case("missingdeps", image_path)

    class FakeRunner:
        def __init__(self, logger):
            self.logger = logger

        @staticmethod
        def missing_dependencies():
            return ["fls", "icat", "mmls"]

    monkeypatch.setattr("app.services.analysis_service.SleuthKitRunner", FakeRunner)
    run_case_analysis("missingdeps", image_path)

    case = read_case("missingdeps")
    assert case.status == "failed"
    assert any("Missing Sleuth Kit dependencies" in error for error in case.errors)


def test_analysis_service_completes_with_empty_results_when_no_artifacts_are_found(monkeypatch, tmp_path):
    from app.utils import config

    monkeypatch.setattr(config, "STORAGE_ROOT", tmp_path / "cases")
    image_path = tmp_path / "sample.img"
    image_path.write_bytes(b"img")
    _seed_case("emptycase", image_path)

    class FakeRunner:
        def __init__(self, logger):
            self.logger = logger

        @staticmethod
        def missing_dependencies():
            return []

        def run_mmls(self, image_path):
            return []

        def run_fls(self, image_path, offset=0):
            return "r/r 1-1-1: /Windows/System32/not_browser_related.txt"

        @staticmethod
        def has_filesystem_indicator(partition):
            return True

    monkeypatch.setattr("app.services.analysis_service.SleuthKitRunner", FakeRunner)
    run_case_analysis("emptycase", image_path)

    case = read_case("emptycase")
    assert case.status == "completed"
    assert case.summary.artifacts_found == 0
    assert case.urls == []
    assert case.downloads == []
