"""CLI module for interactive network forensics analysis."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx

from cli.interactive import render_case_report


BASE_URL = "http://127.0.0.1:8000"


def analyze_image(image_path: str) -> str:
    """Submit an image for analysis and return the case ID."""
    url = f"{BASE_URL}/analyze"
    
    with open(image_path, "rb") as f:
        files = {"disk_image": (Path(image_path).name, f, "application/octet-stream")}
        with httpx.Client() as client:
            response = client.post(url, files=files)
    
    if response.status_code != 200:
        print(f"Error: {response.text}", file=sys.stderr)
        sys.exit(1)
    
    data = response.json()
    return data["case_id"]


def get_case_result(case_id: str) -> dict:
    """Fetch case result from the API."""
    url = f"{BASE_URL}/results/{case_id}"
    with httpx.Client() as client:
        response = client.get(url)
    
    if response.status_code != 200:
        print(f"Error: {response.text}", file=sys.stderr)
        sys.exit(1)
    
    return response.json()


def view_report_interactive(case_id: str) -> None:
    """View case report in interactive mode."""
    from app.models.schemas import CaseResult
    
    case_data = get_case_result(case_id)
    case = CaseResult(**case_data)
    render_case_report(case)


def view_report_static(case_id: str, timeline_limit: int = 10) -> None:
    """View case report in static mode (non-interactive)."""
    url = f"{BASE_URL}/results/{case_id}/report"
    params = {"timeline_limit": timeline_limit}
    with httpx.Client() as client:
        response = client.get(url, params=params)
    
    if response.status_code != 200:
        print(f"Error: {response.text}", file=sys.stderr)
        sys.exit(1)
    
    print(response.text)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Network Forensics CLI Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s analyze disk_image.img          Submit image for analysis
  %(prog)s view <case_id> -i               View report interactively
  %(prog)s view <case_id>                  View static report
  %(prog)s status <case_id>                Check analysis status
        """,
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # Analyze command
    analyze_parser = subparsers.add_parser("analyze", help="Submit disk image for analysis")
    analyze_parser.add_argument(
        "image_path",
        help="Path to the disk image file to analyze",
    )
    
    # View command
    view_parser = subparsers.add_parser("view", help="View case report")
    view_parser.add_argument(
        "case_id",
        help="Case ID to view",
    )
    view_parser.add_argument(
        "-i", "--interactive",
        action="store_true",
        help="Enable interactive mode with pagination",
    )
    view_parser.add_argument(
        "--timeline-limit",
        type=int,
        default=10,
        help="Number of timeline events to show in static mode (default: 10)",
    )
    
    # Status command
    status_parser = subparsers.add_parser("status", help="Check analysis status")
    status_parser.add_argument(
        "case_id",
        help="Case ID to check",
    )
    
    args = parser.parse_args()
    
    if args.command == "analyze":
        case_id = analyze_image(args.image_path)
        print(f"Case submitted: {case_id}")
        print(f"Use '\''%(prog)s view {case_id}'\'' to view results when complete.")
    
    elif args.command == "view":
        if args.interactive:
            view_report_interactive(args.case_id)
        else:
            view_report_static(args.case_id, args.timeline_limit)
    
    elif args.command == "status":
        result = get_case_result(args.case_id)
        print(f"Case: {result['case_id']}")
        print(f"Status: {result['status']}")
        if result.get("started_at"):
            print(f"Started: {result['started_at']}")
        if result.get("completed_at"):
            print(f"Completed: {result['completed_at']}")
    
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
