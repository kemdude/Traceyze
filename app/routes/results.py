from fastapi import APIRouter, HTTPException, Query, Response, status

from app.models.schemas import CaseResult
from app.utils.report_formatter import render_case_report
from app.utils.storage import case_exists, read_case

router = APIRouter(tags=["results"])


@router.get("/results/{case_id}", response_model=CaseResult)
async def get_results(case_id: str) -> CaseResult:
    if not case_exists(case_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Case '\''{case_id}'\'' was not found.",
        )
    return read_case(case_id)


@router.get("/results/{case_id}/report", response_class=Response)
async def get_results_report(
    case_id: str,
    timeline_limit: int = Query(default=10, ge=1, le=100),
) -> Response:
    if not case_exists(case_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Case '\''{case_id}'\'' was not found.",
        )

    case = read_case(case_id)
    report = render_case_report(case, timeline_limit=timeline_limit)
    return Response(content=report, media_type="text/plain; charset=utf-8")
