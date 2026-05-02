from __future__ import annotations

import re
from dataclasses import dataclass
from math import ceil
from typing import Sequence
from urllib.parse import urlparse

from app.models.schemas import CaseResult, DomainRecord, DownloadRecord, TimelineEvent


class Colors:
    """ANSI color codes for terminal-friendly reports."""

    PURPLE = "\033[95m"
    WHITE = "\033[97m"
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    BOLD = "\033[1m"
    RESET = "\033[0m"


@dataclass(frozen=True)
class TimelinePage:
    items: list[TimelineEvent]
    page: int
    total_pages: int
    total_entries: int
    start_entry: int
    end_entry: int


def colorize(text: str, color: str, use_colors: bool = True) -> str:
    """Wrap text with ANSI color codes when color output is enabled."""

    if not use_colors:
        return text
    return f"{color}{text}{Colors.RESET}"


def render_startup_banner(use_colors: bool = True) -> str:
    """Render the CLI startup banner."""

    border = colorize("=" * 74, Colors.PURPLE, use_colors)
    title_lines = [
        " _______                               ",
        "|_   _| __ __ _  ___ ___ _   _ _______ ",
        "  | || '__/ _` |/ __/ _ \\ | | |_  / _ \\",
        "  | || | | (_| | (_|  __/ |_| |/ /  __/",
        "  |_||_|  \\__,_|\\___\\___|\\__, /___\\___|",
        "                         |___/         ",
    ]
    subtitle = "Traceyze | Sleuth Kit terminal for browser and network reconstruction"
    command_hint = "Launch with tez  |  Commands: analyze | report | timeline | results | cases"

    lines = [border]
    for line in title_lines:
        lines.append(colorize(line, Colors.PURPLE, use_colors))
    lines.append(border)
    lines.append(colorize(subtitle, Colors.WHITE, use_colors))
    lines.append(colorize(command_hint, Colors.WHITE, use_colors))
    lines.append(border)
    return "\n".join(lines)


def render_case_report(
    case: CaseResult,
    timeline_limit: int = 10,
    use_colors: bool = True,
    filter_summary: str | None = None,
) -> str:
    """Render a compact case summary report for terminal output."""

    ordered_timeline = sort_timeline_latest_first(case.timeline)
    divider = colorize("-" * 74, Colors.PURPLE, use_colors)
    lines: list[str] = [
        colorize("NETWORK FORENSICS REPORT", Colors.WHITE, use_colors),
        divider,
    ]

    lines.extend(_section_header("CASE", use_colors))
    lines.append(f" - Case ID: {case.case_id}")
    lines.append(f" - Status: {case.status}")
    lines.append(f" - Image: {shorten_middle(case.image_name, max_length=56)}")
    if case.selected_partition is not None:
        lines.append(
            f" - Partition: {shorten_middle(case.selected_partition.description, max_length=44)} "
            f"(offset {case.selected_partition.offset})"
        )
    lines.append("")

    lines.extend(_section_header("SUMMARY", use_colors))
    lines.append(
        f" - Artifacts found: {colorize(str(case.summary.artifacts_found), Colors.GREEN, use_colors)}"
    )
    lines.append(f" - Visits parsed: {case.summary.visits_parsed}")
    lines.append(f" - Downloads parsed: {case.summary.downloads_parsed}")
    lines.append(f" - Domains found: {case.summary.domains_found}")
    lines.append(
        f" - Suspicious domains: "
        f"{colorize(str(case.summary.suspicious_domains), Colors.RED, use_colors)}"
    )
    lines.append("")

    lines.extend(_section_header("WIFI NETWORKS", use_colors))
    if case.wifi_networks:
        for ssid in case.wifi_networks:
            lines.append(f" - {shorten_middle(ssid, max_length=60)}")
    else:
        lines.append(" - None found")
    lines.append("")

    lines.extend(_section_header("VISITED DOMAINS", use_colors))
    if case.domains:
        for domain in case.domains:
            lines.append(f" - {format_domain_line(domain, use_colors)}")
    else:
        lines.append(" - None found")
    lines.append("")

    lines.extend(_section_header("DOWNLOADS", use_colors))
    if case.downloads:
        for download in case.downloads:
            lines.append(f" - {format_download_line(download)}")
    else:
        lines.append(" - None found")
    lines.append("")

    lines.extend(_section_header("TIMELINE", use_colors))
    if filter_summary:
        lines.append(f" - Filters: {filter_summary}")
    timeline_items = ordered_timeline[:timeline_limit]
    if timeline_items:
        for event in timeline_items:
            lines.append(f" - {format_timeline_line(event, use_colors)}")
    else:
        lines.append(" - None found")

    if len(ordered_timeline) > timeline_limit:
        lines.append(f" - ... {len(ordered_timeline) - timeline_limit} more events")

    if case.errors:
        lines.append("")
        lines.extend(_section_header("ERRORS", use_colors))
        for error in case.errors:
            lines.append(f" - {shorten_middle(error, max_length=72)}")

    return "\n".join(lines)


def render_timeline_view(
    case: CaseResult,
    page: int = 1,
    page_size: int = 10,
    use_colors: bool = True,
    filter_summary: str | None = None,
) -> str:
    """Render a paginated timeline-only view for interactive terminal navigation."""

    timeline_page = paginate_timeline(case.timeline, page=page, page_size=page_size)
    divider = colorize("-" * 74, Colors.PURPLE, use_colors)
    lines = [
        colorize("TIMELINE VIEWER", Colors.WHITE, use_colors),
        divider,
    ]
    lines.append(f"Case ID: {case.case_id}")
    lines.append(f"Status: {case.status}")
    lines.append("Order: latest to oldest")
    lines.append(
        f"Page {timeline_page.page}/{timeline_page.total_pages} | "
        f"Entries {timeline_page.start_entry}-{timeline_page.end_entry} of {timeline_page.total_entries} | "
        f"Page size {page_size}"
    )
    lines.append("Controls: [n] next  [p] previous  [q] quit")
    if filter_summary:
        lines.append(f"Filters: {filter_summary}")
    lines.append(divider)

    if timeline_page.items:
        for index, event in enumerate(timeline_page.items, start=timeline_page.start_entry):
            lines.append(f"{index:>3}. {format_timeline_line(event, use_colors)}")
    else:
        lines.append("No timeline events found.")

    return "\n".join(lines)


def paginate_timeline(
    timeline: Sequence[TimelineEvent],
    page: int,
    page_size: int,
) -> TimelinePage:
    """Return one page of timeline items with entry/page metadata."""

    ordered_timeline = sort_timeline_latest_first(timeline)
    total_entries = len(ordered_timeline)
    total_pages = max(1, ceil(total_entries / page_size)) if page_size > 0 else 1
    current_page = min(max(page, 1), total_pages)

    if total_entries == 0:
        return TimelinePage(
            items=[],
            page=1,
            total_pages=1,
            total_entries=0,
            start_entry=0,
            end_entry=0,
        )

    start_index = (current_page - 1) * page_size
    end_index = min(start_index + page_size, total_entries)
    items = ordered_timeline[start_index:end_index]
    return TimelinePage(
        items=items,
        page=current_page,
        total_pages=total_pages,
        total_entries=total_entries,
        start_entry=start_index + 1,
        end_entry=end_index,
    )


def sort_timeline_latest_first(timeline: Sequence[TimelineEvent]) -> list[TimelineEvent]:
    """Sort timestamped events newest-first and keep undated events at the end."""

    timestamped = [event for event in timeline if event.timestamp]
    undated = [event for event in timeline if not event.timestamp]
    timestamped.sort(key=lambda event: event.timestamp or "", reverse=True)
    undated.sort(key=lambda event: (event.event_type, event.description.lower()))
    return timestamped + undated


def _section_header(title: str, use_colors: bool) -> list[str]:
    return [colorize(f"[+] {title}", Colors.PURPLE, use_colors)]


def format_domain_line(domain: DomainRecord, use_colors: bool = True) -> str:
    line = f"{domain.domain} | visits {domain.visit_count}"
    if domain.download_count:
        line += f" | downloads {domain.download_count}"

    if domain.is_suspicious or domain.flags:
        if use_colors:
            line = colorize(line, Colors.RED, use_colors)
            if domain.flags:
                flags_text = colorize(", ".join(domain.flags), Colors.YELLOW, use_colors)
                line += f" [{flags_text}]"
        else:
            line += f" [SUSPICIOUS: {', '.join(domain.flags)}]"
    return line


def format_download_line(download: DownloadRecord) -> str:
    filename = compact_path(download.downloaded_path or "unknown file", max_length=28)
    source = compact_url(download.url, max_length=44) if download.url else shorten_middle(
        download.domain or "unknown source",
        max_length=44,
    )
    return f"{filename} <- {source}"


def format_timeline_line(event: TimelineEvent, use_colors: bool = True) -> str:
    if event.timestamp:
        date_part = event.timestamp[0:10]
        time_part = event.timestamp[11:16]
    else:
        date_part = None
        time_part = "--:--"

    label, body = _timeline_body(event)
    rendered = f"{time_part} {label:<11} {body}"
    if date_part:
        rendered += f" ({date_part})"

    if use_colors:
        if event.event_type == "download":
            return colorize(rendered, Colors.YELLOW, use_colors)
        if event.domain and is_suspicious_domain(event.domain):
            return colorize(rendered, Colors.RED, use_colors)
        if event.event_type == "artifact_found":
            return colorize(rendered, Colors.BLUE, use_colors)
        if event.event_type == "error":
            return colorize(rendered, Colors.RED, use_colors)
        return colorize(rendered, Colors.WHITE, use_colors)

    return rendered


def _timeline_body(event: TimelineEvent) -> tuple[str, str]:
    if event.event_type == "visit":
        target = compact_url(_event_url(event), max_length=54)
        label = "[VISIT]"
        if event.domain and is_suspicious_domain(event.domain):
            label = "[VISIT!]"
        return label, target

    if event.event_type == "download":
        source_input = event.url or event.domain or _event_url(event)
        source = compact_url(source_input, max_length=44)
        target_path = _extract_download_target(event.description)
        filename = compact_path(target_path or "unknown file", max_length=28)
        return "[DOWNLOAD]", f"{filename} <- {source}"

    if event.event_type == "artifact_found":
        details = event.description.removeprefix("Discovered ").strip()
        if " at " in details:
            artifact_name, path_text = details.split(" at ", 1)
            compact = f"{artifact_name} @ {compact_path(path_text, max_length=46)}"
        else:
            compact = shorten_middle(details, max_length=56)
        return "[ARTIFACT]", compact

    return "[ERROR]", shorten_middle(event.description, max_length=56)


def _event_url(event: TimelineEvent) -> str:
    if event.url:
        return event.url

    match = re.search(r"https?://\S+", event.description)
    if match:
        return match.group(0)
    return shorten_middle(event.description.lower(), max_length=54)


def _extract_download_target(description: str) -> str | None:
    prefix = "Downloaded "
    if description.startswith(prefix):
        return description[len(prefix) :].strip()
    return None


def compact_url(url: str | None, max_length: int = 52) -> str:
    if not url:
        return "unknown"

    parsed = urlparse(url)
    if not parsed.scheme and not parsed.netloc:
        return shorten_middle(url, max_length=max_length)

    host = parsed.hostname or parsed.netloc or "unknown"
    prefix = f"{parsed.scheme}://" if parsed.scheme and parsed.scheme.lower() != "https" else ""
    base = f"{prefix}{host}"
    path = parsed.path or ""
    if path in {"", "/"}:
        display = base
    else:
        trimmed = path.strip("/")
        parts = [part for part in trimmed.split("/") if part]
        if parts:
            tail = "/".join(parts[-2:]) if len(parts) > 1 else parts[-1]
            display = f"{base}/.../{tail}" if len(parts) > 2 else f"{base}/{trimmed}"
            if len(display) > max_length and len(parts) > 1:
                display = f"{base}/.../{parts[-1]}"
        else:
            display = base

    if parsed.query:
        display += "?..."

    return shorten_middle(display, max_length=max_length, keep_start=24, keep_end=18)


def compact_path(path: str | None, max_length: int = 36) -> str:
    if not path:
        return "unknown"

    normalized = path.replace("\\", "/").strip()
    if len(normalized) <= max_length:
        return normalized

    parts = [part for part in normalized.split("/") if part]
    if len(parts) <= 2:
        return shorten_middle(normalized, max_length=max_length)

    root = f"{parts[0]}/" if parts and parts[0].endswith(":") else ""
    tail = "/".join(parts[-2:])
    compact = f"{root}.../{tail}" if root else f".../{tail}"
    return shorten_middle(compact, max_length=max_length)


def shorten_middle(text: str, max_length: int = 60, keep_start: int = 28, keep_end: int = 18) -> str:
    if len(text) <= max_length:
        return text

    available = max_length - 3
    start = min(keep_start, max(1, available // 2))
    end = min(keep_end, max(1, available - start))
    if start + end > available:
        end = max(1, available - start)
    return f"{text[:start]}...{text[-end:]}"


def is_suspicious_domain(domain: str) -> bool:
    """Check if a domain appears suspicious based on simple heuristic patterns."""

    suspicious_tlds = [".xyz", ".top", ".club", ".work", ".date", ".bid", ".stream", ".download"]
    suspicious_keywords = ["malware", "phish", "hack", "exploit", "torrent", "crack", "keygen"]

    domain_lower = domain.lower()

    for tld in suspicious_tlds:
        if domain_lower.endswith(tld):
            return True

    for keyword in suspicious_keywords:
        if keyword in domain_lower:
            return True

    return False
