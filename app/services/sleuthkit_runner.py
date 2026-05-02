from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Sequence

from app.models.schemas import PartitionInfo
from app.utils import config


FILESYSTEM_HINTS = ("ntfs", "fat", "exfat", "basic data", "linux", "hfs", "ufs", "ext")


class SleuthKitCommandError(RuntimeError):
    """Raised when a Sleuth Kit command exits unsuccessfully."""

    def __init__(self, command: Sequence[str], stderr: str) -> None:
        joined = " ".join(command)
        super().__init__(f"Command failed: {joined}. {stderr.strip() or 'No stderr output.'}")
        self.command = list(command)
        self.stderr = stderr


class SleuthKitRunner:
    """Thin wrapper around Sleuth Kit CLI calls."""

    def __init__(self, logger) -> None:
        self.logger = logger

    @classmethod
    def resolve_command(cls, command: str) -> str | None:
        direct = shutil.which(command)
        if direct:
            return direct

        env_dir_value = os.environ.get(config.SLEUTHKIT_BIN_DIR_ENV)
        if env_dir_value:
            env_dir = Path(env_dir_value)
            candidate = env_dir / f"{command}.exe"
            if candidate.exists():
                return str(candidate)

        for directory in config.COMMON_SLEUTHKIT_BIN_DIRS:
            candidate = directory / f"{command}.exe"
            if candidate.exists():
                return str(candidate)

        user_path = os.environ.get("PATH", "")
        for segment in user_path.split(";"):
            if not segment:
                continue
            candidate = Path(segment) / f"{command}.exe"
            if candidate.exists():
                return str(candidate)

        return None

    @classmethod
    def missing_dependencies(cls) -> list[str]:
        required = ("mmls", "fls", "icat")
        return [command for command in required if cls.resolve_command(command) is None]

    def _run_text_command(self, command: Sequence[str]) -> str:
        self.logger.info("Running Sleuth Kit command: %s", " ".join(command))
        resolved = self.resolve_command(command[0])
        if not resolved:
            raise SleuthKitCommandError(command, f"Unable to resolve executable for '{command[0]}'.")
        result = subprocess.run(
            [resolved, *list(command[1:])],
            capture_output=True,
            text=True,
            check=False,
            shell=False,
        )
        if result.returncode != 0:
            raise SleuthKitCommandError(command, result.stderr)
        return result.stdout

    def _run_binary_command(self, command: Sequence[str]) -> bytes:
        self.logger.info("Running Sleuth Kit command: %s", " ".join(command))
        resolved = self.resolve_command(command[0])
        if not resolved:
            raise SleuthKitCommandError(command, f"Unable to resolve executable for '{command[0]}'.")
        result = subprocess.run(
            [resolved, *list(command[1:])],
            capture_output=True,
            check=False,
            shell=False,
        )
        if result.returncode != 0:
            stderr = result.stderr.decode("utf-8", errors="ignore")
            raise SleuthKitCommandError(command, stderr)
        return result.stdout

    def run_mmls(self, image_path: Path) -> list[PartitionInfo]:
        output = self._run_text_command(["mmls", str(image_path)])
        return self.parse_mmls_output(output)

    def run_fls(self, image_path: Path, offset: int = 0) -> str:
        command = ["fls", "-r", "-p"]
        if offset:
            command.extend(["-o", str(offset)])
        command.append(str(image_path))
        return self._run_text_command(command)

    def run_istat(self, image_path: Path, inode: str, offset: int = 0) -> str:
        command = ["istat"]
        if offset:
            command.extend(["-o", str(offset)])
        command.extend([str(image_path), inode])
        return self._run_text_command(command)

    def run_icat(self, image_path: Path, inode: str, offset: int = 0) -> bytes:
        command = ["icat"]
        if offset:
            command.extend(["-o", str(offset)])
        command.extend([str(image_path), inode])
        return self._run_binary_command(command)

    @staticmethod
    def parse_mmls_output(output: str) -> list[PartitionInfo]:
        partitions: list[PartitionInfo] = []
        for raw_line in output.splitlines():
            line = raw_line.strip()
            if not line or ":" not in line:
                continue
            pieces = line.split()
            if len(pieces) < 5:
                continue
            slot = pieces[0].rstrip(":")
            numeric_indexes = [index for index, value in enumerate(pieces[1:], start=1) if value.isdigit()]
            if len(numeric_indexes) < 3:
                continue
            start_sector = int(pieces[numeric_indexes[0]])
            length = int(pieces[numeric_indexes[2]])
            description = " ".join(pieces[numeric_indexes[2] + 1 :])
            lower_description = description.lower()
            is_allocated = "unallocated" not in lower_description
            if (
                "unallocated" not in lower_description
                and (slot.lower().startswith("meta") or "table" in lower_description)
            ):
                is_allocated = False
            partitions.append(
                PartitionInfo(
                    slot=slot,
                    offset=start_sector,
                    length=length,
                    description=description,
                    is_allocated=is_allocated,
                )
            )
        return partitions

    @staticmethod
    def has_filesystem_indicator(partition: PartitionInfo) -> bool:
        lower_description = partition.description.lower()
        return any(hint in lower_description for hint in FILESYSTEM_HINTS)
