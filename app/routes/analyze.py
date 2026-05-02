from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile, status

from app.models.schemas import AnalyzeResponse, CaseResult
from app.services.analysis_service import run_case_analysis
from app.utils.helpers import current_timestamp, save_upload_file
from app.utils.storage import ensure_case_dir, write_case
from app.utils.validators import validate_disk_image_upload

router = APIRouter(tags=["analysis"])


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def analyze_disk_image(
    background_tasks: BackgroundTasks,
    disk_image: UploadFile = File(...),
) -> AnalyzeResponse:
    validation_error = validate_disk_image_upload(disk_image.filename, disk_image.content_type)
    if validation_error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=validation_error)

    case_id = uuid4().hex
    case_dir = ensure_case_dir(case_id)
    image_suffix = Path(disk_image.filename or "disk.img").suffix.lower() or ".img"
    image_path = case_dir / f"uploaded_image{image_suffix}"

    await save_upload_file(disk_image, image_path)

    case = CaseResult(
        case_id=case_id,
        status="queued",
        submitted_at=current_timestamp(),
        image_name=disk_image.filename or image_path.name,
        image_path=str(image_path),
    )
    write_case(case)
    background_tasks.add_task(run_case_analysis, case_id, image_path)

    return AnalyzeResponse(
        case_id=case.case_id,
        status=case.status,
        submitted_at=case.submitted_at,
    )
