from __future__ import annotations

from argparse import Namespace
from pathlib import Path
from uuid import uuid4

from app.cli import (
    build_timeline_filter_summary,
    create_case_from_local_image,
    filter_timeline_events,
    parse_filter_datetime,
    render_summary,
    run_cases_command,
    run_results_command,
)
from app.models.schemas import CaseResult, TimelineEvent
from app.utils.storage import read_case, write_case


def _make_test_root(name: str) -> Path:
    root = Path(__file__).resolve().parents[1] / ".test_cli_data" / f"{name}_{uuid4().hex}"
    root.mkdir(parents=True, exist_ok=True)
    return root


def test_create_case_from_local_image_copies_file_and_writes_case(monkeypatch):
    from app.utils import config

    test_root = _make_test_root("create_case")
    monkeypatch.setattr(config, "STORAGE_ROOT", test_root / "cases")
    image_path = test_root / "sample.img"
    image_path.write_bytes(b"forensic-image")

    response = create_case_from_local_image(image_path)
    saved_case = read_case(response.case_id)

    assert response.status == "queued"
    assert saved_case.image_name == "sample.img"
    assert saved_case.status == "queued"
    assert (test_root / "cases" / response.case_id / "uploaded_image.img").read_bytes() == b"forensic-image"


def test_run_results_command_pretty_prints_json(monkeypatch, capsys):
    from app.utils import config

    test_root = _make_test_root("results_case")
    monkeypatch.setattr(config, "STORAGE_ROOT", test_root / "cases")
    case = CaseResult(
        case_id="case-json",
        status="completed",
        submitted_at="2026-04-29T12:00:00Z",
        image_name="sample.img",
        image_path="sample.img",
    )
    write_case(case)

    exit_code = run_results_command(Namespace(case_id="case-json", pretty=True))
    output = capsys.readouterr().out

    assert exit_code == 0
    assert '"case_id": "case-json"' in output
    assert '"status": "completed"' in output


def test_run_cases_command_lists_recent_cases(monkeypatch, capsys):
    from app.utils import config

    test_root = _make_test_root("list_cases")
    monkeypatch.setattr(config, "STORAGE_ROOT", test_root / "cases")
    write_case(
        CaseResult(
            case_id="older-case",
            status="completed",
            submitted_at="2026-04-29T11:00:00Z",
            image_name="older.img",
            image_path="older.img",
        )
    )
    write_case(
        CaseResult(
            case_id="newer-case",
            status="failed",
            submitted_at="2026-04-29T12:00:00Z",
            image_name="newer.img",
            image_path="newer.img",
        )
    )

    exit_code = run_cases_command(Namespace(limit=10))
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "=== SAVED CASES ===" in output
    assert output.index("newer-case") < output.index("older-case")


def test_render_summary_shows_case_counts():
    case = CaseResult(
        case_id="summary-case",
        status="completed",
        submitted_at="2026-04-29T12:00:00Z",
        image_name="sample.img",
        image_path="sample.img",
    )

    output = render_summary(case)

    assert "ANALYSIS COMPLETE" in output
    assert "Artifacts found: 0" in output


def test_filter_timeline_events_supports_since_and_event_type():
    timeline = [
        TimelineEvent(
            timestamp="2026-04-13T09:30:00Z",
            event_type="visit",
            description="Visited https://example.com/portal",
            url="https://example.com/portal",
            domain="example.com",
            source="chrome",
        ),
        TimelineEvent(
            timestamp="2026-04-13T09:45:00Z",
            event_type="download",
            description="Downloaded C:/Users/Alice/Downloads/tool.exe",
            url="http://downloads.example.xyz/tool.exe",
            domain="downloads.example.xyz",
            source="chrome",
        ),
        TimelineEvent(
            event_type="artifact_found",
            description="Discovered registry_ntuser at Users/Alice/NTUSER.DAT",
            source="registry_ntuser",
        ),
    ]

    args = Namespace(
        since="2026-04-13T09:40:00Z",
        until=None,
        event_type="download",
        domain=None,
        source=None,
    )
    filtered = filter_timeline_events(timeline, args)

    assert len(filtered) == 1
    assert filtered[0].event_type == "download"
    assert filtered[0].domain == "downloads.example.xyz"


def test_filter_timeline_events_supports_domain_and_source_filters():
    timeline = [
        TimelineEvent(
            timestamp="2026-04-13T10:05:00Z",
            event_type="visit",
            description="Visited https://portal.mozilla.org/case-notes",
            url="https://portal.mozilla.org/case-notes",
            domain="portal.mozilla.org",
            source="firefox",
        ),
        TimelineEvent(
            timestamp="2026-04-13T09:45:00Z",
            event_type="download",
            description="Downloaded C:/Users/Alice/Downloads/tool.exe",
            url="http://downloads.example.xyz/tool.exe",
            domain="downloads.example.xyz",
            source="chrome",
        ),
    ]

    args = Namespace(
        since=None,
        until=None,
        event_type="all",
        domain="mozilla",
        source="firefox",
    )
    filtered = filter_timeline_events(timeline, args)
    summary = build_timeline_filter_summary(timeline, filtered, args)

    assert len(filtered) == 1
    assert filtered[0].source == "firefox"
    assert "domain~mozilla" in summary
    assert "source~firefox" in summary
    assert "matched=1/2" in summary


def test_parse_filter_datetime_accepts_date_only():
    parsed = parse_filter_datetime("2026-04-13", end_of_day=False)

    assert parsed.isoformat() == "2026-04-13T00:00:00+00:00"
