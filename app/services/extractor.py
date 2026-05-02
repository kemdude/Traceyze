from __future__ import annotations

from pathlib import Path

from app.models.schemas import ArtifactRecord
from app.services.sleuthkit_runner import SleuthKitCommandError, SleuthKitRunner
from app.utils.helpers import sanitize_filename


class ArtifactExtractor:
    """Extracts matched artifacts from the image with icat."""

    def __init__(self, runner: SleuthKitRunner, logger) -> None:
        self.runner = runner
        self.logger = logger

    def extract(self, image_path: Path, artifacts: list[ArtifactRecord], case_dir: Path) -> list[ArtifactRecord]:
        artifacts_dir = case_dir / "artifacts"
        artifacts_dir.mkdir(parents=True, exist_ok=True)

        for artifact in artifacts:
            file_name = sanitize_filename(f"{artifact.kind}_{artifact.inode}_{Path(artifact.path).name}")
            destination = artifacts_dir / file_name
            try:
                content = self.runner.run_icat(
                    image_path=image_path,
                    inode=artifact.inode,
                    offset=artifact.partition_offset,
                )
                destination.write_bytes(content)
                artifact.extracted_path = str(destination)
            except SleuthKitCommandError as exc:
                artifact.error = str(exc)
                self.logger.warning("Failed to extract %s: %s", artifact.path, exc)

        return artifacts
