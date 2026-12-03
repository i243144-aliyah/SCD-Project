from fastapi import APIRouter, Response
from ideacommon.schemas import TraceRecord

from ..services.trace_log import log_records

router = APIRouter()


@router.post("/trace", status_code=204)
async def collect_trace(records: list[TraceRecord]) -> Response:
    log_records(records)
    return Response(status_code=204)
