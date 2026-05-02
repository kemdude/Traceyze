from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.models.schemas import AnalyzeResponse, CaseResult
from app.services.analysis_service import run_case_analysis
from app.utils.helpers import current_timestamp
from app.utils.logging import set_console_logging
from app.utils.report_formatter import (
    colorize,
    paginate_timeline,
    render_case_report,
    render_startup_banner,
    render_timeline_view,
)
from app.utils.storage import case_exists, ensure_case_dir, read_case, write_case
from app.utils.validators import validate_disk_image_upload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tez",
        description="Traceyze command-line interface.",
    )
    parser.add_argument(
        "--no-banner",
        action="store_true",
        help="Disable the startup banner.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze_parser = subparsers.add_parser("analyze", help="Analyze a disk image synchronously.")
    analyze_parser.add_argument("image_path", help="Path to the raw/DD disk image.")
    analyze_parser.add_argument(
        "--output",
        choices=("summary", "json", "report"),
        default="summary",
        help="How to display the result after analysis completes.",
    )
    analyze_parser.add_argument(
        "--timeline-limit",
        type=int,
        default=10,
        help="Timeline entries to include when using report output.",
    )
    analyze_parser.add_argument(
        "--no-colors",
        action="store_true",
        help="Disable ANSI color output for report-style output.",
    )
    analyze_parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show Sleuth Kit and analysis logs in the console while running.",
    )
    add_timeline_filter_arguments(analyze_parser)

    results_parser = subparsers.add_parser("results", help="Show a saved case as JSON.")
    results_parser.add_argument("case_id", help="Case identifier to display.")
    results_parser.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print the JSON payload.",
    )

    report_parser = subparsers.add_parser("report", help="Render a saved case as a plain-text report.")
    report_parser.add_argument("case_id", help="Case identifier to render.")
    report_parser.add_argument(
        "--timeline-limit",
        type=int,
        default=10,
        help="Timeline entries to include in the report.",
    )
    report_parser.add_argument(
        "--no-colors",
        action="store_true",
        help="Disable ANSI color output.",
    )
    add_timeline_filter_arguments(report_parser)

    timeline_parser = subparsers.add_parser(
        "timeline",
        help="Open the interactive timeline viewer for a saved case.",
    )
    timeline_parser.add_argument("case_id", help="Case identifier to open.")
    timeline_parser.add_argument(
        "--page-size",
        type=int,
        default=5,
        help="Number of entries to show per page.",
    )
    timeline_parser.add_argument(
        "--no-colors",
        action="store_true",
        help="Disable ANSI color output.",
    )
    add_timeline_filter_arguments(timeline_parser)

    list_parser = subparsers.add_parser("cases", help="List saved analysis cases.")
    list_parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Maximum number of recent cases to show.",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if should_render_banner(args):
        print(render_startup_banner(use_colors=should_use_colors(args)))
        print()

    if args.command == "analyze":
        return run_analyze_command(args)
    if args.command == "results":
        return run_results_command(args)
    if args.command == "report":
        return run_report_command(args)
    if args.command == "timeline":
        return run_timeline_command(args)
    if args.command == "cases":
        return run_cases_command(args)

    parser.error(f"Unknown command: {args.command}")
    return 2


def run_analyze_command(args: argparse.Namespace) -> int:
    image_path = Path(args.image_path).expanduser().resolve()
    if not image_path.exists() or not image_path.is_file():
        print(f"Disk image not found: {image_path}")
        return 1

    validation_error = validate_disk_image_upload(image_path.name, None)
    if validation_error:
        print(validation_error)
        return 1

    response = create_case_from_local_image(image_path)
    print(f"[+] Created case {response.case_id}")
    print(f"[+] Status: {response.status}")
    print("[+] Running analysis...")

    set_console_logging(args.verbose)
    run_case_analysis(response.case_id, Path(read_case(response.case_id).image_path))
    case = read_case(response.case_id)

    if args.output == "json":
        print(case.model_dump_json(indent=2))
    elif args.output == "report":
        filtered_timeline = filter_timeline_events(case.timeline, args)
        filtered_case = case.model_copy(update={"timeline": filtered_timeline})
        print(
            render_case_report(
                filtered_case,
                timeline_limit=max(1, args.timeline_limit),
                use_colors=not args.no_colors,
                filter_summary=build_timeline_filter_summary(case.timeline, filtered_timeline, args),
            )
        )
    else:
        print(render_summary(case))

    return 0 if case.status == "completed" else 1


def run_results_command(args: argparse.Namespace) -> int:
    case = load_case_or_exit(args.case_id)
    if case is None:
        return 1

    if args.pretty:
        print(case.model_dump_json(indent=2))
    else:
        print(json.dumps(case.model_dump(mode="json")))
    return 0


def run_report_command(args: argparse.Namespace) -> int:
    case = load_case_or_exit(args.case_id)
    if case is None:
        return 1

    filtered_timeline = filter_timeline_events(case.timeline, args)
    filtered_case = case.model_copy(update={"timeline": filtered_timeline})
    print(
        render_case_report(
            filtered_case,
            timeline_limit=max(1, args.timeline_limit),
            use_colors=not args.no_colors,
            filter_summary=build_timeline_filter_summary(case.timeline, filtered_timeline, args),
        )
    )
    return 0


def run_timeline_command(args: argparse.Namespace) -> int:
    case = load_case_or_exit(args.case_id)
    if case is None:
        return 1

    return interactive_timeline(
        case.case_id,
        page_size=max(1, args.page_size),
        use_colors=not args.no_colors,
        filter_args=args,
    )


def run_cases_command(args: argparse.Namespace) -> int:
    from app.utils import config

    storage_root = config.STORAGE_ROOT
    if not storage_root.exists():
        print("No cases found.")
        return 0

    case_files = sorted(storage_root.glob("*/case.json"), reverse=True)
    cases: list[CaseResult] = []
    for case_file in case_files:
        try:
            payload = json.loads(case_file.read_text(encoding="utf-8"))
            cases.append(CaseResult.model_validate(payload))
        except Exception:
            continue

    cases.sort(key=lambda case: case.submitted_at, reverse=True)
    if not cases:
        print("No cases found.")
        return 0

    print("=== SAVED CASES ===")
    for case in cases[: max(1, args.limit)]:
        print(
            f"{case.case_id} | {case.status:<9} | {case.submitted_at} | "
            f"{case.image_name}"
        )
    return 0


def create_case_from_local_image(image_path: Path) -> AnalyzeResponse:
    case_id = uuid4().hex
    case_dir = ensure_case_dir(case_id)
    image_suffix = image_path.suffix.lower() or ".img"
    destination = case_dir / f"uploaded_image{image_suffix}"
    copy_local_image(image_path, destination)

    case = CaseResult(
        case_id=case_id,
        status="queued",
        submitted_at=current_timestamp(),
        image_name=image_path.name,
        image_path=str(destination),
    )
    write_case(case)

    return AnalyzeResponse(
        case_id=case.case_id,
        status=case.status,
        submitted_at=case.submitted_at,
    )


def copy_local_image(source: Path, destination: Path, chunk_size: int = 1024 * 1024) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as src, destination.open("wb") as dst:
        shutil.copyfileobj(src, dst, length=chunk_size)


def load_case_or_exit(case_id: str) -> CaseResult | None:
    if not case_exists(case_id):
        print(f"Case '{case_id}' was not found.")
        return None
    return read_case(case_id)


def render_summary(case: CaseResult) -> str:
    status_label = "ANALYSIS COMPLETE" if case.status == "completed" else "ANALYSIS FAILED"
    divider = colorize("-" * 74, "\033[95m")
    return "\n".join(
        [
            status_label,
            divider,
            f"Case ID: {case.case_id}",
            f"Status: {case.status}",
            f"Image: {case.image_name}",
            f"Artifacts found: {case.summary.artifacts_found}",
            f"Visits parsed: {case.summary.visits_parsed}",
            f"Downloads parsed: {case.summary.downloads_parsed}",
            f"Domains found: {case.summary.domains_found}",
            f"Suspicious domains: {case.summary.suspicious_domains}",
        ]
    )


def interactive_timeline(
    case_id: str,
    page_size: int = 5,
    use_colors: bool = True,
    filter_args: argparse.Namespace | None = None,
) -> int:
    page = 1
    while True:
        case = read_case(case_id)
        filtered_timeline = filter_timeline_events(case.timeline, filter_args)
        filtered_case = case.model_copy(update={"timeline": filtered_timeline})
        page = paginate_timeline(filtered_case.timeline, page=page, page_size=page_size).page
        clear_screen()
        print(
            render_timeline_view(
                filtered_case,
                page=page,
                page_size=page_size,
                use_colors=use_colors,
                filter_summary=build_timeline_filter_summary(case.timeline, filtered_timeline, filter_args),
            )
        )

        key = read_key()
        if key == "q":
            clear_screen()
            print("Timeline viewer closed.")
            return 0
        if key == "n":
            page += 1
        elif key == "p":
            page -= 1
        page = max(1, page)


def read_key() -> str:
    try:
        import msvcrt

        while True:
            key = msvcrt.getwch().lower()
            if key in {"n", "p", "q"}:
                return key
    except ImportError:
        return input("Enter command [n/p/q]: ").strip().lower()[:1]


def clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def should_render_banner(args: argparse.Namespace) -> bool:
    if getattr(args, "no_banner", False):
        return False
    if args.command == "results" and not getattr(args, "pretty", False):
        return False
    if args.command == "analyze" and getattr(args, "output", "") == "json":
        return False
    return True


def should_use_colors(args: argparse.Namespace) -> bool:
    return not getattr(args, "no_colors", False)


def add_timeline_filter_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--since",
        help="Only include timeline events on or after this UTC date/time (YYYY-MM-DD or ISO 8601).",
    )
    parser.add_argument(
        "--until",
        help="Only include timeline events on or before this UTC date/time (YYYY-MM-DD or ISO 8601).",
    )
    parser.add_argument(
        "--event-type",
        choices=("all", "visit", "download", "artifact_found", "error"),
        default="all",
        help="Filter timeline by event type.",
    )
    parser.add_argument(
        "--domain",
        help="Only include timeline events matching this domain fragment.",
    )
    parser.add_argument(
        "--source",
        help="Only include timeline events matching this source/browser fragment.",
    )


def filter_timeline_events(timeline, args: argparse.Namespace | None) -> list:
    if args is None:
        return list(timeline)

    since_dt = parse_filter_datetime(getattr(args, "since", None), end_of_day=False)
    until_dt = parse_filter_datetime(getattr(args, "until", None), end_of_day=True)
    event_type = getattr(args, "event_type", "all")
    domain_filter = (getattr(args, "domain", None) or "").strip().lower()
    source_filter = (getattr(args, "source", None) or "").strip().lower()

    filtered = []
    for event in timeline:
        if event_type != "all" and event.event_type != event_type:
            continue

        if domain_filter:
            haystack = " ".join(part for part in [event.domain, event.url, event.description] if part).lower()
            if domain_filter not in haystack:
                continue

        if source_filter:
            haystack = " ".join(part for part in [event.source, event.description] if part).lower()
            if source_filter not in haystack:
                continue

        if since_dt or until_dt:
            if not event.timestamp:
                continue
            event_dt = parse_event_timestamp(event.timestamp)
            if event_dt is None:
                continue
            if since_dt and event_dt < since_dt:
                continue
            if until_dt and event_dt > until_dt:
                continue

        filtered.append(event)

    return filtered


def build_timeline_filter_summary(original_timeline, filtered_timeline, args: argparse.Namespace | None) -> str | None:
    if args is None:
        return None

    parts: list[str] = []
    if getattr(args, "event_type", "all") != "all":
        parts.append(f"type={args.event_type}")
    if getattr(args, "since", None):
        parts.append(f"since={args.since}")
    if getattr(args, "until", None):
        parts.append(f"until={args.until}")
    if getattr(args, "domain", None):
        parts.append(f"domain~{args.domain}")
    if getattr(args, "source", None):
        parts.append(f"source~{args.source}")

    if not parts:
        return None

    parts.append(f"matched={len(filtered_timeline)}/{len(original_timeline)}")
    return " | ".join(parts)


def parse_filter_datetime(value: str | None, end_of_day: bool) -> datetime | None:
    if not value:
        return None

    raw = value.strip()
    if not raw:
        return None

    try:
        if len(raw) == 10 and raw.count("-") == 2:
            dt = datetime.fromisoformat(raw)
            if end_of_day:
                dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
            return dt.replace(tzinfo=timezone.utc)

        normalized = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError as exc:
        raise SystemExit(
            f"Invalid date/time value '{value}'. Use YYYY-MM-DD or ISO 8601 like 2026-04-13T09:30:00Z."
        ) from exc


def parse_event_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
