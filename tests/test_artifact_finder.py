from app.models.schemas import PartitionInfo
from app.services.artifact_finder import find_relevant_artifacts, parse_fls_output, score_partition


def test_parse_fls_output_extracts_inode_and_path():
    output = r"""
r/r 128-128-3: /Users/Alice/AppData/Local/Google/Chrome/User Data/Default/History
r/r * 144-128-1: /Users/Alice/NTUSER.DAT
"""
    entries = parse_fls_output(output, partition_offset=2048)

    assert len(entries) == 2
    assert entries[0].inode == "128-128-3"
    assert entries[0].path.endswith("/History")
    assert entries[1].deleted is True


def test_find_relevant_artifacts_detects_browser_and_registry_targets():
    output = r"""
r/r 128-128-3: /Users/Alice/AppData/Local/Google/Chrome/User Data/Default/History
r/r 256-128-1: /Users/Alice/AppData/Local/Microsoft/Edge/User Data/Default/History
r/r 512-128-1: /Users/Alice/AppData/Roaming/Mozilla/Firefox/Profiles/abcd.default-release/places.sqlite
r/r 1024-128-1: /Users/Alice/NTUSER.DAT
r/r 2048-128-1: /Windows/System32/config/SOFTWARE
"""
    artifacts = find_relevant_artifacts(parse_fls_output(output, partition_offset=2048))
    kinds = {artifact.kind for artifact in artifacts}

    assert {"chrome_history", "edge_history", "firefox_history", "registry_ntuser", "registry_software"} <= kinds


def test_score_partition_prefers_allocated_browser_partition():
    partition = PartitionInfo(
        slot="01",
        offset=2048,
        length=1000,
        description="NTFS / exFAT (0x07)",
        is_allocated=True,
    )
    artifacts = find_relevant_artifacts(
        parse_fls_output(
            "r/r 128-128-3: /Users/Alice/AppData/Local/Google/Chrome/User Data/Default/History",
            partition_offset=2048,
        )
    )
    assert score_partition(partition, artifacts) >= 10
