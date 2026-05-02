from __future__ import annotations

import sqlite3
from regipy.registry import RegistryHive
from pathlib import Path

from app.models.schemas import ArtifactRecord, DownloadRecord, UrlRecord
from app.utils.helpers import extract_host, extract_ip_from_host, normalize_path, unique_preserve_order


def chrome_time_to_iso(value: int | None) -> str | None:
    if value in (None, 0):
        return None
    unix_seconds = (int(value) / 1_000_000) - 11_644_473_600
    return _seconds_to_iso(unix_seconds)


def firefox_time_to_iso(value: int | None) -> str | None:
    if value in (None, 0):
        return None
    unix_seconds = int(value) / 1_000_000
    return _seconds_to_iso(unix_seconds)


def _seconds_to_iso(value: float) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(value, tz=timezone.utc).isoformat().replace("+00:00", "Z")


class ArtifactParser:
    def __init__(self, logger) -> None:
        self.logger = logger

    def parse(self, artifacts: list[ArtifactRecord]) -> dict[str, list]:
        urls: list[UrlRecord] = []
        downloads: list[DownloadRecord] = []
        possible_ips: list[str] = []
        wifi_networks: list[str] = []
        errors: list[str] = []

        for artifact in artifacts:
            if artifact.error:
                errors.append(artifact.error)
                continue

            if not artifact.extracted_path:
                continue

            extracted_path = Path(artifact.extracted_path)

            try:
                if artifact.parser == "chrome":
                    parsed = self._parse_chromium_history(extracted_path, artifact)

                elif artifact.parser == "firefox":
                    parsed = self._parse_firefox_places(extracted_path, artifact)

                elif artifact.kind == "registry_ntuser":
                    parsed = self._parse_ntuser(extracted_path)

                else:
                    parsed = {"urls": [], "downloads": [], "possible_ips": [], "wifi": []}

                artifact.parsed = True

                urls.extend(parsed.get("urls", []))
                downloads.extend(parsed.get("downloads", []))
                possible_ips.extend(parsed.get("possible_ips", []))

                if "wifi" in parsed:
                    wifi_networks.extend(parsed["wifi"])

            except Exception as exc:
                artifact.error = f"Failed to parse {artifact.path}: {exc}"
                errors.append(artifact.error)
                self.logger.warning("Parser failure for %s: %s", artifact.path, exc)

        return {
            "urls": urls,
            "downloads": downloads,
            "possible_ips": unique_preserve_order(possible_ips),
            "wifi_networks": unique_preserve_order(wifi_networks),
            "errors": errors,
        }

    def _parse_chromium_history(self, db_path: Path, artifact: ArtifactRecord) -> dict[str, list]:
        urls: list[UrlRecord] = []
        downloads: list[DownloadRecord] = []
        possible_ips: list[str] = []

        with self._connect_readonly(db_path) as connection:
            table_names = self._table_names(connection)

            if {"urls", "visits"}.issubset(table_names):
                rows = connection.execute("""
                    SELECT urls.url, urls.title, visits.visit_time
                    FROM visits
                    JOIN urls ON visits.url = urls.id
                    WHERE urls.url IS NOT NULL AND urls.url != ''
                    ORDER BY visits.visit_time ASC
                """).fetchall()

                for row in rows:
                    domain = extract_host(row["url"])
                    urls.append(
                        UrlRecord(
                            url=row["url"],
                            domain=domain,
                            title=row["title"] or "",
                            timestamp=chrome_time_to_iso(row["visit_time"]),
                            source_browser=artifact.browser,
                            source_artifact=artifact.path,
                        )
                    )
                    ip_address = extract_ip_from_host(domain)
                    if ip_address:
                        possible_ips.append(ip_address)

            if "downloads" in table_names:
                chain_map = {}
                if "downloads_url_chains" in table_names:
                    chain_rows = connection.execute(
                        """
                        SELECT id, url, chain_index
                        FROM downloads_url_chains
                        ORDER BY id ASC, chain_index ASC
                        """
                    ).fetchall()
                    for chain_row in chain_rows:
                        chain_map.setdefault(chain_row["id"], chain_row["url"])

                rows = connection.execute(
                    """
                    SELECT id, target_path, start_time, tab_url
                    FROM downloads
                    ORDER BY id ASC
                    """
                ).fetchall()

                for row in rows:
                    download_url = chain_map.get(row["id"]) or row["tab_url"]
                    download_domain = extract_host(download_url)
                    downloads.append(
                        DownloadRecord(
                            url=download_url,
                            domain=download_domain,
                            downloaded_path=normalize_path(row["target_path"]),
                            timestamp=chrome_time_to_iso(row["start_time"]),
                            source_browser=artifact.browser,
                            source_artifact=artifact.path,
                        )
                    )
                    ip_address = extract_ip_from_host(download_domain)
                    if ip_address:
                        possible_ips.append(ip_address)

        return {"urls": urls, "downloads": downloads, "possible_ips": possible_ips}

    def _parse_firefox_places(self, db_path: Path, artifact: ArtifactRecord) -> dict[str, list]:
        urls: list[UrlRecord] = []

        with self._connect_readonly(db_path) as connection:
            if {"moz_places", "moz_historyvisits"}.issubset(self._table_names(connection)):
                rows = connection.execute("""
                    SELECT moz_places.url, moz_places.title, moz_historyvisits.visit_date
                    FROM moz_historyvisits
                    JOIN moz_places ON moz_historyvisits.place_id = moz_places.id
                    ORDER BY moz_historyvisits.visit_date ASC
                """).fetchall()

                for row in rows:
                    domain = extract_host(row["url"])
                    urls.append(
                        UrlRecord(
                            url=row["url"],
                            domain=domain,
                            title=row["title"] or "",
                            timestamp=firefox_time_to_iso(row["visit_date"]),
                            source_browser=artifact.browser,
                            source_artifact=artifact.path,
                        )
                    )

        return {"urls": urls, "downloads": [], "possible_ips": []}

    def _parse_ntuser(self, hive_path: Path) -> dict[str, list]:
        wifi_networks = []

        try:
            hive = RegistryHive(str(hive_path))
            key = hive.get_key(
                "Software\\Microsoft\\Windows\\CurrentVersion\\NetworkList\\Profiles"
            )

            for subkey in key.iter_subkeys():
                profile_name = None
                for value in subkey.iter_values():
                    if value.name == "ProfileName":
                        profile_name = str(value.value)
                        break
                wifi_networks.append(profile_name or subkey.name)

        except Exception as e:
            self.logger.warning("NTUSER parsing failed: %s", e)

        return {
            "urls": [],
            "downloads": [],
            "possible_ips": [],
            "wifi": wifi_networks,
        }

    @staticmethod
    def _connect_readonly(db_path: Path) -> sqlite3.Connection:
        conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _table_names(connection: sqlite3.Connection) -> set[str]:
        rows = connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        return {row["name"] for row in rows}
