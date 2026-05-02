from __future__ import annotations

from pathlib import Path

from app.models.schemas import ArtifactRecord, PartitionInfo, TimelineEvent
from app.services.artifact_finder import find_relevant_artifacts, parse_fls_output, score_partition
from app.services.extractor import ArtifactExtractor
from app.services.parser import ArtifactParser
from app.services.reconstruction import ReconstructionService
from app.services.sleuthkit_runner import SleuthKitCommandError, SleuthKitRunner
from app.utils.helpers import current_timestamp
from app.utils.logging import get_case_logger
from app.utils.storage import get_case_dir, read_case, write_case


def run_case_analysis(case_id: str, image_path: Path) -> None:
    case = read_case(case_id)
    case.status = "running"
    case.started_at = current_timestamp()
    write_case(case)

    case_dir = get_case_dir(case_id)
    logger = get_case_logger(case_dir, case_id)
    runner = SleuthKitRunner(logger)

    try:
        missing = runner.missing_dependencies()
        if missing:
            raise RuntimeError(
                "Missing Sleuth Kit dependencies on PATH: " + ", ".join(sorted(missing))
            )

        selected_partition, artifacts = _discover_partition_and_artifacts(runner, image_path, logger)
        case.selected_partition = selected_partition
        case.artifacts = artifacts
        write_case(case)

        extractor = ArtifactExtractor(runner, logger)
        extracted_artifacts = extractor.extract(image_path, artifacts, case_dir)

        parser = ArtifactParser(logger)
        parsed = parser.parse(extracted_artifacts)

        combined_errors = list(case.errors)
        combined_errors.extend(parsed["errors"])
        for artifact in extracted_artifacts:
            if artifact.error and artifact.error not in combined_errors:
                combined_errors.append(artifact.error)

        reconstruction = ReconstructionService(logger)
        output = reconstruction.build_output(
            artifacts=extracted_artifacts,
            urls=parsed["urls"],
            downloads=parsed["downloads"],
            possible_ips=parsed["possible_ips"],
            wifi_networks=parsed.get("wifi_networks", []),
            errors=combined_errors,
        )

        case.artifacts = extracted_artifacts
        case.urls = parsed["urls"]
        case.downloads = parsed["downloads"]
        case.domains = output["domains"]
        case.timeline = output["timeline"]
        case.summary = output["summary"]
        case.possible_ips = output["possible_ips"]
        case.wifi_networks = output["wifi_networks"]
        case.errors = combined_errors
        case.status = "completed"
        case.completed_at = current_timestamp()
        write_case(case)
    except Exception as exc:  # noqa: BLE001
        failed_case = read_case(case_id)
        failed_case.status = "failed"
        failed_case.completed_at = current_timestamp()
        message = str(exc)
        if message not in failed_case.errors:
            failed_case.errors.append(message)
        failed_case.timeline.append(
            TimelineEvent(
                timestamp=current_timestamp(),
                event_type="error",
                description=message,
                source="analysis",
            )
        )
        write_case(failed_case)
        logger.exception("Analysis failed for case %s", case_id)


def _discover_partition_and_artifacts(
    runner: SleuthKitRunner,
    image_path: Path,
    logger,
) -> tuple[PartitionInfo, list[ArtifactRecord]]:
    try:
        partitions = runner.run_mmls(image_path)
    except SleuthKitCommandError as exc:
        logger.warning("mmls failed for %s, falling back to full image scan: %s", image_path, exc)
        partitions = []

    candidates = partitions or [
        PartitionInfo(
            slot="image",
            offset=0,
            length=None,
            description="Whole image scan",
            is_allocated=True,
        )
    ]

    ranked_candidates: list[tuple[int, PartitionInfo, list[ArtifactRecord]]] = []
    fls_errors: list[str] = []

    for partition in candidates:
        try:
            fls_output = runner.run_fls(image_path, partition.offset)
            entries = parse_fls_output(fls_output, partition.offset)
            artifacts = find_relevant_artifacts(entries)
            ranked_candidates.append((score_partition(partition, artifacts), partition, artifacts))
        except SleuthKitCommandError as exc:
            fls_errors.append(str(exc))
            logger.warning("fls failed on partition offset %s: %s", partition.offset, exc)

    if not ranked_candidates:
        raise RuntimeError(
            "Unable to enumerate filesystem contents with fls. " + " | ".join(fls_errors)
        )

    ranked_candidates.sort(
        key=lambda item: (
            item[0],
            len(item[2]),
            item[1].is_allocated,
            runner.has_filesystem_indicator(item[1]),
        ),
        reverse=True,
    )
    _, best_partition, best_artifacts = ranked_candidates[0]
    return best_partition, best_artifacts
