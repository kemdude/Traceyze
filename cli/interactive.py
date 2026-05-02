from __future__ import annotations

import msvcrt
import sys

from app.models.schemas import CaseResult, DomainRecord, DownloadRecord, TimelineEvent


# ANSI color codes
class Colors:
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN = "\033[96m"
    WHITE = "\033[97m"
    BOLD = "\033[1m"
    RESET = "\033[0m"


def colorize(text: str, color: str) -> str:
    """Wrap text with ANSI color codes."""
    return f"{color}{text}{Colors.RESET}"


def render_case_report(case: CaseResult) -> None:
    """Display case report with interactive timeline pagination (Windows version)."""
    # Print static sections
    print(colorize("=== NETWORK FORENSICS REPORT ===", Colors.BOLD))
    print()

    # Case section
    print(colorize("[+] CASE", Colors.CYAN))
    print(f" - Case ID: {case.case_id}")
    print(f" - Status: {case.status}")
    print(f" - Image: {case.image_name}")
    if case.selected_partition is not None:
        print(
            f" - Partition: {case.selected_partition.description} "
            f"(offset {case.selected_partition.offset})"
        )
    print()

    # Summary section
    print(colorize("[+] SUMMARY", Colors.CYAN))
    print(f" - Artifacts found: {colorize(str(case.summary.artifacts_found), Colors.GREEN)}")
    print(f" - Visits parsed: {case.summary.visits_parsed}")
    print(f" - Downloads parsed: {case.summary.downloads_parsed}")
    print(f" - Domains found: {case.summary.domains_found}")
    print(f" - Suspicious domains: {colorize(str(case.summary.suspicious_domains), Colors.RED)}")
    print()

    # WiFi networks
    print(colorize("[+] WIFI NETWORKS", Colors.CYAN))
    if case.wifi_networks:
        for ssid in case.wifi_networks:
            print(f" - {ssid}")
    else:
        print(" - None found")
    print()

    # Domains section - flag suspicious in red
    print(colorize("[+] VISITED DOMAINS", Colors.CYAN))
    if case.domains:
        for domain in case.domains:
            print(f" - {format_domain_line(domain)}")
    else:
        print(" - None found")
    print()

    # Downloads section
    print(colorize("[+] DOWNLOADS", Colors.CYAN))
    if case.downloads:
        for download in case.downloads:
            print(f" - {format_download_line(download)}")
    else:
        print(" - None found")
    print()

    # Interactive timeline section
    if case.timeline:
        interactive_timeline_viewer(case.timeline)
    else:
        print(colorize("[+] TIMELINE", Colors.CYAN))
        print(" - No timeline events")
        print()

    # Errors if any
    if case.errors:
        print(colorize("[+] ERRORS", Colors.RED))
        for error in case.errors:
            print(f" - {error}")


def format_domain_line(domain: DomainRecord) -> str:
    """Format domain line with color for suspicious domains."""
    parts = [f"{domain.domain} ({domain.visit_count} visits"]
    if domain.download_count:
        parts.append(f", {domain.download_count} downloads")
    parts.append(")")
    line = "".join(parts)
    
    if domain.is_suspicious or domain.flags:
        line = colorize(line, Colors.RED)
        if domain.flags:
            line += f" [{colorize(", ".join(domain.flags), Colors.YELLOW)}]"
    return line


def format_download_line(download: DownloadRecord) -> str:
    """Format download line."""
    filename = download.downloaded_path or "unknown file"
    source = download.domain or download.url or "unknown source"
    if download.downloaded_path:
        filename = download.downloaded_path.replace("\\", "/").split("/")[-1]
    return f"{filename} from {source}"


def format_timeline_line(event: TimelineEvent) -> str:
    """Format timeline event line with color for suspicious events."""
    if event.timestamp:
        date_part = event.timestamp[0:10]
        time_part = event.timestamp[11:16]
        label = f"{date_part} {time_part}"
    else:
        label = "--"

    description = event.description.lower()
    
    # Color based on event type and content
    if event.event_type == "download":
        colored_desc = colorize(description, Colors.YELLOW)
    elif event.domain and is_suspicious_domain(event.domain):
        colored_desc = colorize(description, Colors.RED)
    elif event.event_type == "artifact_found":
        colored_desc = colorize(description, Colors.BLUE)
    else:
        colored_desc = description
    
    return f"{label} -> {colored_desc}"


def is_suspicious_domain(domain: str) -> bool:
    """Check if domain appears suspicious based on common patterns."""
    suspicious_tlds = [".xyz", ".top", ".club", ".work", ".date", ".bid", ".stream", ".download"]
    suspicious_keywords = ["malware", "phish", "hack", "exploit", "torrent", "crack", "keygen"]
    
    domain_lower = domain.lower()
    
    # Check for suspicious TLDs
    for tld in suspicious_tlds:
        if domain_lower.endswith(tld):
            return True
    
    # Check for suspicious keywords
    for keyword in suspicious_keywords:
        if keyword in domain_lower:
            return True
    
    return False


def interactive_timeline_viewer(timeline: list[TimelineEvent], page_size: int = 50) -> None:
    """Interactive timeline viewer with pagination (Windows version)."""
    total_items = len(timeline)
    total_pages = (total_items + page_size - 1) // page_size
    current_page = 0
    
    while True:
        # Clear screen and display page
        print("\033[2J\033[H", end="")  # Clear screen
        
        print(colorize("[+] TIMELINE", Colors.CYAN))
        print(f"    Page {current_page + 1} of {total_pages} (showing {page_size} events per page)")
        print()
        
        start_idx = current_page * page_size
        end_idx = min(start_idx + page_size, total_items)
        
        for i in range(start_idx, end_idx):
            event = timeline[i]
            print(f" - {format_timeline_line(event)}")
        
        print()
        print(colorize("--- Navigation ---", Colors.BOLD))
        print("  [n] Next page    [p] Previous page    [q] Quit")
        print()
        
        # Get user input (Windows version using msvcrt)
        try:
            ch = msvcrt.getwch().lower()
            if ch == "n":
                if current_page < total_pages - 1:
                    current_page += 1
            elif ch == "p":
                if current_page > 0:
                    current_page -= 1
            elif ch == "q":
                # Clear screen and exit
                print("\033[2J\033[H", end="")
                break
        except (EOFError, KeyboardInterrupt):
            print("\033[2J\033[H", end="")
            break
