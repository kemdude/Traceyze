from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PartitionInfo(BaseModel):
    slot: str
    offset: int
    length: int | None = None
    description: str
    is_allocated: bool = True


class FileSystemEntry(BaseModel):
    inode: str
    name: str
    entry_type: str
    path: str
    deleted: bool = False
    partition_offset: int = 0


class ArtifactRecord(BaseModel):
    kind: str
    inode: str
    path: str
    partition_offset: int = 0
    parser: str | None = None
    browser: str | None = None
    extracted_path: str | None = None
    parsed: bool = False
    deleted: bool = False
    error: str | None = None


class UrlRecord(BaseModel):
    url: str
    domain: str | None = None
    title: str | None = None
    timestamp: str | None = None
    source_browser: str | None = None
    source_artifact: str | None = None
    visit_type: Literal["visit", "download"] = "visit"


class DownloadRecord(BaseModel):
    url: str | None = None
    domain: str | None = None
    downloaded_path: str | None = None
    timestamp: str | None = None
    source_browser: str | None = None
    source_artifact: str | None = None


class DomainRecord(BaseModel):
    domain: str
    visit_count: int = 0
    download_count: int = 0
    is_suspicious: bool = False
    flags: list[str] = Field(default_factory=list)
    sample_urls: list[str] = Field(default_factory=list)


class TimelineEvent(BaseModel):
    timestamp: str | None = None
    event_type: Literal["artifact_found", "visit", "download", "error"] = "visit"
    description: str
    url: str | None = None
    domain: str | None = None
    source: str | None = None


class SummaryStats(BaseModel):
    artifacts_found: int = 0
    visits_parsed: int = 0
    downloads_parsed: int = 0
    domains_found: int = 0
    suspicious_domains: int = 0


class AnalyzeResponse(BaseModel):
    case_id: str
    status: Literal["queued", "running", "completed", "failed"]
    submitted_at: str


class CaseResult(BaseModel):
    case_id: str
    status: Literal["queued", "running", "completed", "failed"]
    submitted_at: str
    started_at: str | None = None
    completed_at: str | None = None
    image_name: str
    image_path: str
    selected_partition: PartitionInfo | None = None
    summary: SummaryStats = Field(default_factory=SummaryStats)
    domains: list[DomainRecord] = Field(default_factory=list)
    urls: list[UrlRecord] = Field(default_factory=list)
    downloads: list[DownloadRecord] = Field(default_factory=list)
    timeline: list[TimelineEvent] = Field(default_factory=list)
    artifacts: list[ArtifactRecord] = Field(default_factory=list)
    possible_ips: list[str] = Field(default_factory=list)
    wifi_networks: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
