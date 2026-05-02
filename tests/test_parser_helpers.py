import sqlite3
import logging

from app.models.schemas import ArtifactRecord
from app.services.parser import ArtifactParser, chrome_time_to_iso, firefox_time_to_iso


def test_chrome_and_firefox_timestamp_converters_are_deterministic():
    assert chrome_time_to_iso(11644473600000000) == "1970-01-01T00:00:00Z"
    assert firefox_time_to_iso(1_000_000) == "1970-01-01T00:00:01Z"


def test_parser_extracts_visits_from_chromium_history(monkeypatch):
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, title TEXT)")
    connection.execute("CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER)")
    connection.execute(
        "INSERT INTO urls (id, url, title) VALUES (1, 'http://192.168.1.10/login', 'Router Login')"
    )
    connection.execute("INSERT INTO visits (id, url, visit_time) VALUES (1, 1, 11644473601000000)")
    connection.commit()

    parser = ArtifactParser(logging.getLogger("test.parser"))
    monkeypatch.setattr(parser, "_connect_readonly", staticmethod(lambda db_path: connection))
    artifact = ArtifactRecord(
        kind="chrome_history",
        inode="1",
        path="/Users/Alice/AppData/Local/Google/Chrome/User Data/Default/History",
        partition_offset=2048,
        parser="chrome",
        browser="chrome",
    )
    parsed = parser._parse_chromium_history("History", artifact)

    assert parsed["urls"][0].domain == "192.168.1.10"
    assert parsed["possible_ips"] == ["192.168.1.10"]


def test_parser_extracts_download_url_from_chromium_history(monkeypatch):
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, title TEXT)")
    connection.execute("CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER)")
    connection.execute(
        "CREATE TABLE downloads (id INTEGER PRIMARY KEY, target_path TEXT, start_time INTEGER, tab_url TEXT)"
    )
    connection.execute(
        "CREATE TABLE downloads_url_chains (id INTEGER, chain_index INTEGER, url TEXT)"
    )
    connection.execute(
        "INSERT INTO downloads (id, target_path, start_time, tab_url) VALUES (1, 'C:/Users/Alice/Downloads/tool.exe', 11644473601000000, 'http://fallback.example/tool.exe')"
    )
    connection.execute(
        "INSERT INTO downloads_url_chains (id, chain_index, url) VALUES (1, 0, 'http://downloads.example.xyz/tool.exe')"
    )
    connection.commit()

    parser = ArtifactParser(logging.getLogger("test.parser"))
    monkeypatch.setattr(parser, "_connect_readonly", staticmethod(lambda db_path: connection))
    artifact = ArtifactRecord(
        kind="chrome_history",
        inode="1",
        path="/Users/Alice/AppData/Local/BraveSoftware/Brave-Browser/User Data/Default/History",
        partition_offset=0,
        parser="chrome",
        browser="brave",
    )
    parsed = parser._parse_chromium_history("History", artifact)

    assert parsed["downloads"][0].url == "http://downloads.example.xyz/tool.exe"
    assert parsed["downloads"][0].domain == "downloads.example.xyz"


def test_parser_uses_provided_chromium_database_path(monkeypatch):
    parser = ArtifactParser(logging.getLogger("test.parser"))
    captured = {}

    def fake_connect(db_path):
        captured["db_path"] = db_path
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, title TEXT)")
        connection.execute("CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER, visit_time INTEGER)")
        connection.execute(
            "INSERT INTO urls (id, url, title) VALUES (1, 'https://traceyze.local/case', 'Traceyze Case')"
        )
        connection.execute("INSERT INTO visits (id, url, visit_time) VALUES (1, 1, 11644473602000000)")
        connection.commit()
        return connection

    monkeypatch.setattr(parser, "_connect_readonly", staticmethod(fake_connect))
    artifact = ArtifactRecord(
        kind="chrome_history",
        inode="9",
        path="/Users/Alice/AppData/Local/Google/Chrome/User Data/Default/History",
        partition_offset=0,
        parser="chrome",
        browser="chrome",
    )
    parsed = parser._parse_chromium_history("expected-history-db", artifact)

    assert parsed["urls"][0].url == "https://traceyze.local/case"
    assert captured["db_path"] == "expected-history-db"
