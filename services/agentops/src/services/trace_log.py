import logging

from ideacommon.logging import run_id_var
from ideacommon.schemas import TraceRecord

logger = logging.getLogger(__name__)


def log_records(records: list[TraceRecord]) -> None:
    # TODO(P08/P10/P21): Persist traces in AgentOps.
    for record in records:
        token = run_id_var.set(record.run_id)
        try:
            logger.info("Received trace from %s (step %s, %s)", record.agent,
                        record.step_id, record.kind)
        finally:
            run_id_var.reset(token)
