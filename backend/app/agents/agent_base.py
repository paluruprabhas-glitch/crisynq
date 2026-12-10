import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.db_models import AgentMessage, AgentRun


class BaseAgentResult:
    def __init__(
        self,
        agent_name: str,
        output: Dict[str, Any],
        evidence: List[str],
        confidence: float,
        execution_mode: str,
        execution_time_ms: int,
        connected_agents: List[str],
        error_message: Optional[str] = None,
    ):
        self.agent_name = agent_name
        self.output = output
        self.evidence = evidence
        self.confidence = max(0.0, min(1.0, round(confidence, 3)))
        self.execution_mode = execution_mode
        self.execution_time_ms = execution_time_ms
        self.connected_agents = connected_agents
        self.error_message = error_message


def persist_agent_run(
    db: Session,
    *,
    workflow_run_id: str,
    incident_id: str,
    agent_name: str,
    current_task: str,
    input_payload: Dict[str, Any],
    result: BaseAgentResult,
    is_simulated: bool = False,
) -> AgentRun:
    now = datetime.now(timezone.utc)
    run = AgentRun(
        id=str(uuid.uuid4()),
        workflow_run_id=workflow_run_id,
        incident_id=incident_id,
        agent_name=agent_name,
        status="failed" if result.error_message else "completed",
        current_task=current_task,
        execution_mode=result.execution_mode,
        execution_time_ms=result.execution_time_ms,
        input_payload=input_payload,
        output_payload=result.output,
        evidence=result.evidence,
        confidence=result.confidence,
        error_message=result.error_message,
        connected_agents=result.connected_agents,
        is_simulated=is_simulated,
        started_at=now,
        completed_at=now,
    )
    db.add(run)
    return run


def persist_agent_message(
    db: Session,
    *,
    workflow_run_id: str,
    incident_id: str,
    sender_agent: str,
    recipient_agent: str,
    message_type: str,
    summary: str,
    payload: Dict[str, Any],
    is_simulated: bool = False,
) -> AgentMessage:
    msg = AgentMessage(
        id=str(uuid.uuid4()),
        workflow_run_id=workflow_run_id,
        incident_id=incident_id,
        sender_agent=sender_agent,
        recipient_agent=recipient_agent,
        message_type=message_type,
        summary=summary,
        payload=payload,
        is_simulated=is_simulated,
    )
    db.add(msg)
    return msg


class Timer:
    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, *_args):
        self.elapsed_ms = max(1, int((time.perf_counter() - self.start) * 1000))
