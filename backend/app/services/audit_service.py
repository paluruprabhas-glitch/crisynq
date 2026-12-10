import logging
from typing import Any, Dict, List, Optional, Set

from fastapi import WebSocket
from sqlalchemy.orm import Session

from app.models.db_models import AuditLog, Notification, User

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manages active WebSocket clients for live dashboard, agent runs, and simulated GPS feeds."""

    def __init__(self):
        self.active_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.discard(websocket)

    async def broadcast(self, event_type: str, payload: Dict[str, Any]):
        stale: List[WebSocket] = []
        message = {"event": event_type, "data": payload}
        for conn in list(self.active_connections):
            try:
                await conn.send_json(message)
            except Exception as exc:
                logger.debug("Pruning disconnected WebSocket client (%s)", type(exc).__name__)
                stale.append(conn)
        for conn in stale:
            self.active_connections.discard(conn)


ws_manager = ConnectionManager()


def record_audit_log(
    db: Session,
    *,
    actor_user: Optional[User],
    actor_role: str,
    action: str,
    entity_type: str,
    entity_id: str,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    is_simulated: bool = False,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user.id if actor_user else None,
        actor_role=actor_role,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        details=details or {},
        ip_address=ip_address,
        is_simulated=is_simulated,
    )
    db.add(entry)
    return entry


def create_notification(
    db: Session,
    *,
    category: str,
    severity: str,
    title: str,
    message: str,
    target_role: Optional[str] = None,
    user_id: Optional[str] = None,
    related_entity_type: Optional[str] = None,
    related_entity_id: Optional[str] = None,
    is_simulated: bool = False,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        target_role=target_role,
        category=category,
        severity=severity,
        title=title[:200],
        message=message,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        email_dispatched=False,
        is_read=False,
        is_simulated=is_simulated,
    )
    db.add(notif)
    return notif
