"""Generate a sample raw FAT image with browser forensic artifacts.

This helper is optional and is not required by the API at runtime.
It creates a small raw disk image that contains:
- Chrome History SQLite database
- Firefox places.sqlite database
- Windows registry-hive placeholder files

The resulting image is useful for demoing the API end to end.
"""

from __future__ import annotations

import argparse
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from pyfatfs.PyFat import PyFat
from pyfatfs.PyFatFS import PyFatFS


IMAGE_SIZE_BYTES = 64 * 1024 * 1024


def chrome_timestamp(dt: datetime) -> int:
    epoch = datetime(1601, 1, 1, tzinfo=timezone.utc)
    return int((dt - epoch).total_seconds() * 1_000_000)


def firefox_timestamp(dt: datetime) -> int:
    return int(dt.timestamp() * 1_000_000)


def build_chrome_history_db(db_path: Path) -> bytes:
    connection = sqlite3.connect(db_path)
    connection.execute(
        "CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, title TEXT)"
    )
    connection.execute(
        "CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER)"
    )
    connection.execute(
        """
        CREATE TABLE downloads (
            id INTEGER PRIMARY KEY,
            target_path TEXT,
            start_time INTEGER,
            tab_url TEXT
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE downloads_url_chains (
            id INTEGER,
            chain_index INTEGER,
            url TEXT
        )
        """
    )

    visit_1 = datetime(2026, 4, 13, 9, 30, tzinfo=timezone.utc)
    visit_2 = datetime(2026, 4, 13, 9, 42, tzinfo=timezone.utc)
    download_time = datetime(2026, 4, 13, 9, 45, tzinfo=timezone.utc)

    connection.execute(
        "INSERT INTO urls (id, url, title) VALUES (?, ?, ?)",
        (1, "https://example.com/portal", "Example Portal"),
    )
    connection.execute(
        "INSERT INTO urls (id, url, title) VALUES (?, ?, ?)",
        (2, "http://downloads.example.xyz/tool.exe", "Tool Download"),
    )
    connection.execute(
        "INSERT INTO visits (id, url, visit_time) VALUES (?, ?, ?)",
        (1, 1, chrome_timestamp(visit_1)),
    )
    connection.execute(
        "INSERT INTO visits (id, url, visit_time) VALUES (?, ?, ?)",
        (2, 2, chrome_timestamp(visit_2)),
    )
    connection.execute(
        "INSERT INTO downloads (id, target_path, start_time, tab_url) VALUES (?, ?, ?, ?)",
        (
            1,
            "C:/Users/Alice/Downloads/tool.exe",
            chrome_timestamp(download_time),
            "http://downloads.example.xyz/tool.exe",
        ),
    )
    connection.execute(
        "INSERT INTO downloads_url_chains (id, chain_index, url) VALUES (?, ?, ?)",
        (1, 0, "http://downloads.example.xyz/tool.exe"),
    )
    connection.commit()
    connection.close()
    return db_path.read_bytes()


def build_firefox_places_db(db_path: Path) -> bytes:
    connection = sqlite3.connect(db_path)
    connection.execute(
        "CREATE TABLE moz_places (id INTEGER PRIMARY KEY, url TEXT, title TEXT)"
    )
    connection.execute(
        """
        CREATE TABLE moz_historyvisits (
            id INTEGER PRIMARY KEY,
            place_id INTEGER,
            visit_date INTEGER
        )
        """
    )

    visit_time = datetime(2026, 4, 13, 10, 5, tzinfo=timezone.utc)
    connection.execute(
        "INSERT INTO moz_places (id, url, title) VALUES (?, ?, ?)",
        (1, "https://portal.mozilla.org/case-notes", "Case Notes"),
    )
    connection.execute(
        "INSERT INTO moz_historyvisits (id, place_id, visit_date) VALUES (?, ?, ?)",
        (1, 1, firefox_timestamp(visit_time)),
    )
    connection.commit()
    connection.close()
    return db_path.read_bytes()


def build_sample_image(output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(b"\x00" * IMAGE_SIZE_BYTES)

    pyfat = PyFat()
    pyfat.mkfs(
        filename=str(output_path),
        fat_type=PyFat.FAT_TYPE_FAT16,
        size=IMAGE_SIZE_BYTES,
        label="NETFORENSIC",
    )
    pyfat.close()

    with tempfile.TemporaryDirectory() as temp_dir_name:
        temp_dir = Path(temp_dir_name)
        chrome_db = build_chrome_history_db(temp_dir / "History")
        firefox_db = build_firefox_places_db(temp_dir / "places.sqlite")

        fs = PyFatFS(str(output_path), read_only=False)
        try:
            fs.makedirs("Users/Alice/AppData/Local/Google/Chrome/User Data/Default", recreate=True)
            fs.makedirs("Users/Alice/AppData/Roaming/Mozilla/Firefox/Profiles/demo.default-release", recreate=True)
            fs.makedirs("Windows/System32/config", recreate=True)
            fs.makedirs("Users/Alice/Downloads", recreate=True)

            fs.writebytes(
                "Users/Alice/AppData/Local/Google/Chrome/User Data/Default/History",
                chrome_db,
            )
            fs.writebytes(
                "Users/Alice/AppData/Roaming/Mozilla/Firefox/Profiles/demo.default-release/places.sqlite",
                firefox_db,
            )
            fs.writebytes("Users/Alice/NTUSER.DAT", b"Synthetic registry hive placeholder")
            fs.writebytes("Windows/System32/config/SOFTWARE", b"Synthetic SOFTWARE hive")
            fs.writebytes("Windows/System32/config/SYSTEM", b"Synthetic SYSTEM hive")
        finally:
            fs.close()

    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a sample forensic disk image.")
    parser.add_argument(
        "--output",
        default="sample_data/network_forensics_sample.img",
        help="Output path for the generated raw image.",
    )
    args = parser.parse_args()

    output_path = Path(args.output).resolve()
    created = build_sample_image(output_path)
    print(created)


if __name__ == "__main__":
    main()
