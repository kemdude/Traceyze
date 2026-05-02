from __future__ import annotations

from app.models.schemas import (
    ArtifactRecord,
    DomainRecord,
    DownloadRecord,
    SummaryStats,
    TimelineEvent,
    UrlRecord,
)
from app.utils import config
from app.utils.helpers import current_timestamp, extract_host, unique_preserve_order


class ReconstructionService:
    """Builds the final response document from parsed artifacts."""

    def __init__(self, logger) -> None:
        self.logger = logger

    def build_output(
        self,
        artifacts: list[ArtifactRecord],
        urls: list[UrlRecord],
        downloads: list[DownloadRecord],
        possible_ips: list[str],
        wifi_networks: list[str],
        errors: list[str],
    ) -> dict[str, object]:
        domains = self._build_domains(urls, downloads)
        timeline = self._build_timeline(artifacts, urls, downloads, errors)
        summary = SummaryStats(
            artifacts_found=len(artifacts),
            visits_parsed=len(urls),
            downloads_parsed=len(downloads),
            domains_found=len(domains),
            suspicious_domains=sum(1 for record in domains if record.is_suspicious),
        )

        return {
            "summary": summary,
            "domains": domains,
            "timeline": timeline,
            "possible_ips": unique_preserve_order(possible_ips),
            "wifi_networks": unique_preserve_order(wifi_networks),
        }

    def _build_domains(
        self,
        urls: list[UrlRecord],
        downloads: list[DownloadRecord],
    ) -> list[DomainRecord]:
        buckets: dict[str, DomainRecord] = {}

        for record in urls:
            domain = (record.domain or extract_host(record.url) or "").lower()
            if not domain:
                continue
            domain_record = buckets.setdefault(domain, DomainRecord(domain=domain))
            domain_record.visit_count += 1
            if record.url and record.url not in domain_record.sample_urls and len(domain_record.sample_urls) < 3:
                domain_record.sample_urls.append(record.url)
            self._apply_suspicion(domain_record, record.url)

        for record in downloads:
            domain = (record.domain or extract_host(record.url) or "").lower()
            if not domain:
                continue
            domain_record = buckets.setdefault(domain, DomainRecord(domain=domain))
            domain_record.download_count += 1
            if record.url and record.url not in domain_record.sample_urls and len(domain_record.sample_urls) < 3:
                domain_record.sample_urls.append(record.url)
            self._apply_suspicion(domain_record, record.url)

        return sorted(buckets.values(), key=lambda item: (not item.is_suspicious, item.domain))

    def _apply_suspicion(self, record: DomainRecord, url: str | None) -> None:
        if not url:
            return
        if url.lower().startswith("http://") and "non_https" not in record.flags:
            record.flags.append("non_https")
        tld = record.domain.rsplit(".", 1)[-1] if "." in record.domain else record.domain
        if tld and tld not in config.COMMON_TLDS and "uncommon_tld" not in record.flags:
            record.flags.append("uncommon_tld")
        record.is_suspicious = bool(record.flags)

    def _build_timeline(
        self,
        artifacts: list[ArtifactRecord],
        urls: list[UrlRecord],
        downloads: list[DownloadRecord],
        errors: list[str],
    ) -> list[TimelineEvent]:
        timeline: list[TimelineEvent] = []

        for artifact in artifacts:
            timeline.append(
                TimelineEvent(
                    event_type="artifact_found",
                    description=f"Discovered {artifact.kind} at {artifact.path}",
                    source=artifact.browser or artifact.kind,
                )
            )

        for record in urls:
            timeline.append(
                TimelineEvent(
                    timestamp=record.timestamp,
                    event_type="visit",
                    description=f"Visited {record.url}",
                    url=record.url,
                    domain=record.domain,
                    source=record.source_browser,
                )
            )

        for record in downloads:
            timeline.append(
                TimelineEvent(
                    timestamp=record.timestamp,
                    event_type="download",
                    description=f"Downloaded {record.downloaded_path or 'unknown file'}",
                    url=record.url,
                    domain=record.domain,
                    source=record.source_browser,
                )
            )

        for error in errors:
            timeline.append(
                TimelineEvent(
                    timestamp=current_timestamp(),
                    event_type="error",
                    description=error,
                    source="analysis",
                )
            )

        return sorted(timeline, key=lambda event: (event.timestamp is None, event.timestamp or "", event.event_type))
