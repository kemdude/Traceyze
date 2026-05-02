from __future__ import annotations

import json
from pathlib import Path

from app.models.schemas import CaseResult
from app.utils import config


def ensure_storage_root() -> Path:
    config.STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    return config.STORAGE_ROOT


def get_case_dir(case_id: str) -> Path:
    return ensure_storage_root() / case_id


def ensure_case_dir(case_id: str) -> Path:
    case_dir = get_case_dir(case_id)
    case_dir.mkdir(parents=True, exist_ok=True)
    return case_dir


def get_case_file(case_id: str) -> Path:
    return get_case_dir(case_id) / "case.json"


def case_exists(case_id: str) -> bool:
    return get_case_file(case_id).exists()


def write_case(case: CaseResult) -> None:
    case_file = get_case_file(case.case_id)
    case_file.parent.mkdir(parents=True, exist_ok=True)
    payload = case.model_dump_json(indent=2)
    temp_path = case_file.with_suffix(".tmp")
    temp_path.write_text(payload, encoding="utf-8")
    try:
        temp_path.replace(case_file)
    except PermissionError:
        # Some Windows environments block atomic replace on synced or protected paths.
        case_file.write_text(payload, encoding="utf-8")
        if temp_path.exists():
            try:
                temp_path.unlink()
            except PermissionError:
                pass


def read_case(case_id: str) -> CaseResult:
    payload = json.loads(get_case_file(case_id).read_text(encoding="utf-8"))
    return CaseResult.model_validate(payload)
