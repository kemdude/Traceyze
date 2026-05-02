from app.models.schemas import CaseResult, TimelineEvent
from app.utils.report_formatter import (
    compact_url,
    paginate_timeline,
    render_case_report,
    render_startup_banner,
    render_timeline_view,
)


def build_case_with_timeline() -> CaseResult:
    return CaseResult(
        case_id="timeline-case",
        status="completed",
        submitted_at="2026-04-29T09:00:00Z",
        image_name="sample.img",
        image_path="sample.img",
        timeline=[
            TimelineEvent(
                timestamp="2026-04-13T09:30:00Z",
                event_type="visit",
                description="Visited https://example.com/portal",
                domain="example.com",
                source="chrome",
            ),
            TimelineEvent(
                timestamp="2026-04-13T10:05:00Z",
                event_type="visit",
                description="Visited https://portal.mozilla.org/case-notes",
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
            TimelineEvent(
                event_type="artifact_found",
                description="Discovered chrome_history at Users/Alice/.../History",
                source="chrome",
            ),
        ],
    )


def test_render_case_report_shows_latest_timeline_entries_first():
    case = build_case_with_timeline()

    report = render_case_report(case, timeline_limit=3, use_colors=False)

    newest_index = report.index("10:05 [VISIT]     portal.mozilla.org/case-notes (2026-04-13)")
    middle_index = report.index("09:45 [DOWNLOAD]  C:/.../Downloads/tool.exe <- http://downloads.example.xyz/tool.exe (2026-04-13)")
    oldest_index = report.index("09:30 [VISIT]     example.com/portal (2026-04-13)")
    assert newest_index < middle_index < oldest_index


def test_paginate_timeline_returns_page_counts_and_entry_bounds():
    case = build_case_with_timeline()

    page = paginate_timeline(case.timeline, page=2, page_size=2)

    assert page.page == 2
    assert page.total_pages == 2
    assert page.total_entries == 4
    assert page.start_entry == 3
    assert page.end_entry == 4
    assert page.items[0].timestamp == "2026-04-13T09:30:00Z"
    assert page.items[1].timestamp is None


def test_render_timeline_view_includes_navigation_metadata():
    case = build_case_with_timeline()

    view = render_timeline_view(
        case,
        page=1,
        page_size=2,
        use_colors=False,
        filter_summary="type=visit | since=2026-04-13 | matched=2/4",
    )

    assert "Page 1/2 | Entries 1-2 of 4 | Page size 2" in view
    assert "Controls: [n] next  [p] previous  [q] quit" in view
    assert "Filters: type=visit | since=2026-04-13 | matched=2/4" in view
    assert "  1. 10:05 [VISIT]     portal.mozilla.org/case-notes (2026-04-13)" in view


def test_compact_url_trims_long_https_links():
    compact = compact_url("https://subdomain.example.com/really/long/path/to/resource/index.html", max_length=36)

    assert compact.startswith("subdomain.example.com/")
    assert compact.endswith("index.html")
    assert "https://" not in compact
    assert "..." in compact


def test_render_startup_banner_contains_tool_identity():
    banner = render_startup_banner(use_colors=False)

    assert "Traceyze" in banner
    assert "Launch with tez" in banner
    assert "Commands: analyze | report | timeline | results | cases" in banner
