import logging

from app.models.schemas import ArtifactRecord, UrlRecord
from app.services.reconstruction import ReconstructionService


def test_reconstruction_flags_non_https_and_uncommon_tld():
    service = ReconstructionService(logging.getLogger("test"))
    urls = [
        UrlRecord(
            url="http://downloads.example.xyz/file.exe",
            domain="downloads.example.xyz",
            timestamp="2026-04-12T21:18:02Z",
            source_browser="chrome",
            source_artifact="History",
        )
    ]
    output = service.build_output(
        artifacts=[
            ArtifactRecord(
                kind="chrome_history",
                inode="123",
                path="/Users/Alice/.../History",
                partition_offset=2048,
                parser="chrome",
                browser="chrome",
            )
        ],
        urls=urls,
        downloads=[],
        possible_ips=[],
        wifi_networks=[],
        errors=[],
    )

    domain = output["domains"][0]
    assert domain.is_suspicious is True
    assert "non_https" in domain.flags
    assert "uncommon_tld" in domain.flags
    assert output["summary"].suspicious_domains == 1
