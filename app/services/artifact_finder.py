from __future__ import annotations

from app.models.schemas import ArtifactRecord, FileSystemEntry, PartitionInfo
from app.services.sleuthkit_runner import SleuthKitRunner
from app.utils.helpers import normalize_path


ARTIFACT_WEIGHTS = {
    "chrome_history": 5,
    "edge_history": 5,
    "firefox_history": 5,
    "registry_ntuser": 1,
    "registry_software": 1,
    "registry_system": 1,
}


def parse_fls_output(output: str, partition_offset: int = 0) -> list[FileSystemEntry]:
    entries: list[FileSystemEntry] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or ":" not in line:
            continue
        left, right = line.split(":", 1)
        tokens = left.split()
        if len(tokens) < 2:
            continue
        entry_type = tokens[0]
        inode = tokens[-1]
        deleted = "*" in tokens[1:-1]
        path = normalize_path(right.strip())
        if not path:
            continue
        entries.append(
            FileSystemEntry(
                inode=inode,
                name=path.split("/")[-1],
                entry_type=entry_type,
                path=path,
                deleted=deleted,
                partition_offset=partition_offset,
            )
        )
    return entries


def find_relevant_artifacts(entries: list[FileSystemEntry]) -> list[ArtifactRecord]:
    matches: list[ArtifactRecord] = []
    for entry in entries:
        normalized = entry.path.lower()
        record: ArtifactRecord | None = None

        if (
            normalized.endswith("/history")
            and "/appdata/local/google/chrome/user data/" in normalized
        ):
            record = ArtifactRecord(
                kind="chrome_history",
                inode=entry.inode,
                path=entry.path,
                partition_offset=entry.partition_offset,
                parser="chrome",
                browser="chrome",
                deleted=entry.deleted,
            )
        elif (
            normalized.endswith("/history")
            and "/appdata/local/microsoft/edge/user data/" in normalized
        ):
            record = ArtifactRecord(
                kind="edge_history",
                inode=entry.inode,
                path=entry.path,
                partition_offset=entry.partition_offset,
                parser="chrome",
                browser="edge",
                deleted=entry.deleted,
            )
        elif (
            normalized.endswith("/places.sqlite")
            and "/appdata/roaming/mozilla/firefox/profiles/" in normalized
        ):
            record = ArtifactRecord(
                kind="firefox_history",
                inode=entry.inode,
                path=entry.path,
                partition_offset=entry.partition_offset,
                parser="firefox",
                browser="firefox",
                deleted=entry.deleted,
            )
        elif normalized.endswith("/ntuser.dat"):
            record = ArtifactRecord(
                kind="registry_ntuser",
                inode=entry.inode,
                path=entry.path,
                partition_offset=entry.partition_offset,
                deleted=entry.deleted,
            )
        elif normalized.endswith("/windows/system32/config/software"):
            record = ArtifactRecord(
                kind="registry_software",
                inode=entry.inode,
                path=entry.path,
                partition_offset=entry.partition_offset,
                deleted=entry.deleted,
            )
        elif normalized.endswith("/windows/system32/config/system"):
            record = ArtifactRecord(
                kind="registry_system",
                inode=entry.inode,
                path=entry.path,
                partition_offset=entry.partition_offset,
                deleted=entry.deleted,
            )

        if record is not None:
            matches.append(record)
    return matches


def score_partition(partition: PartitionInfo, artifacts: list[ArtifactRecord]) -> int:
    score = 0
    if partition.is_allocated:
        score += 3
    if SleuthKitRunner.has_filesystem_indicator(partition):
        score += 2
    score += sum(ARTIFACT_WEIGHTS.get(artifact.kind, 0) for artifact in artifacts)
    return score
