from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.db_models import AffectedLocation, EmergencyIncident, User
from app.schemas.api_schemas import IncidentCreate, IncidentUpdate
from app.security.auth import get_client_ip, get_current_user, require_roles
from app.security.guardrails import sanitize_text, sanitize_untrusted_dict
from app.services.audit_service import create_notification, record_audit_log

router = APIRouter(prefix="/api/incidents", tags=["Incident Management"])


def _serialize_incident(inc: EmergencyIncident) -> dict:
    return {
        "id": inc.id,
        "title": inc.title,
        "disaster_type": inc.disaster_type,
        "location_name": inc.location_name,
        "latitude": inc.latitude,
        "longitude": inc.longitude,
        "description": inc.description,
        "affected_population": inc.affected_population,
        "severity": inc.severity,
        "status": inc.status,
        "infrastructure_damage": inc.infrastructure_damage,
        "reported_road_disruptions": inc.reported_road_disruptions,
        "required_supplies": inc.required_supplies,
        "incident_time": inc.incident_time.isoformat() if inc.incident_time else None,
        "reported_by": inc.reported_by,
        "is_simulated": inc.is_simulated,
        "simulation_session_id": inc.simulation_session_id,
        "created_at": inc.created_at.isoformat() if inc.created_at else None,
        "affected_locations": [
            {
                "id": loc.id,
                "name": loc.name,
                "latitude": loc.latitude,
                "longitude": loc.longitude,
                "affected_population": loc.affected_population,
                "severity": loc.severity,
                "hazard_classification": loc.hazard_classification,
                "access_notes": loc.access_notes,
            }
            for loc in (inc.affected_locations or [])
        ],
    }


@router.get("")
def list_incidents(
    include_simulated: bool = False,
    severity: Optional[str] = None,
    disaster_type: Optional[str] = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(EmergencyIncident)
    if not include_simulated:
        q = q.filter(EmergencyIncident.is_simulated.is_(False))
    if severity:
        q = q.filter(EmergencyIncident.severity == severity)
    if disaster_type:
        q = q.filter(EmergencyIncident.disaster_type == disaster_type)
    rows = q.order_by(EmergencyIncident.created_at.desc()).all()
    return [_serialize_incident(r) for r in rows]


@router.get("/{incident_id}")
def get_incident(incident_id: str, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    inc = db.query(EmergencyIncident).filter(EmergencyIncident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    return _serialize_incident(inc)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    request: Request,
    current_user: User = Depends(require_roles("emergency_coordinator", "field_responder")),
    db: Session = Depends(get_db),
):
    safe_roads = [sanitize_untrusted_dict(r) for r in payload.reported_road_disruptions]
    inc = EmergencyIncident(
        title=sanitize_text(payload.title, 200),
        disaster_type=payload.disaster_type,
        location_name=sanitize_text(payload.location_name, 200),
        latitude=payload.latitude,
        longitude=payload.longitude,
        description=sanitize_text(payload.description, 4000),
        affected_population=payload.affected_population,
        severity=payload.severity,
        status="reported",
        infrastructure_damage=sanitize_text(payload.infrastructure_damage, 2000),
        reported_road_disruptions=safe_roads,
        required_supplies=[sanitize_text(s, 60) for s in payload.required_supplies],
        incident_time=payload.incident_time or datetime.now(timezone.utc),
        reported_by=current_user.id,
        is_simulated=False,
    )
    db.add(inc)
    db.flush()

    db.add(
        AffectedLocation(
            incident_id=inc.id,
            name=inc.location_name,
            latitude=inc.latitude,
            longitude=inc.longitude,
            affected_population=inc.affected_population,
            severity=inc.severity,
            hazard_classification="reported_hazard",
            access_notes="Primary reported incident perimeter",
            is_simulated=False,
        )
    )

    create_notification(
        db,
        category="new_emergency",
        severity="critical" if inc.severity == "critical" else "warning",
        title=f"New {inc.disaster_type.title()} Incident: {inc.title}",
        message=f"Severity {inc.severity.upper()} reported at {inc.location_name} ({inc.affected_population:,} affected).",
        target_role="emergency_coordinator",
        related_entity_type="emergency_incident",
        related_entity_id=inc.id,
    )
    record_audit_log(
        db,
        actor_user=current_user,
        actor_role=current_user.role.name if current_user.role else "field_responder",
        action="incident_created",
        entity_type="emergency_incident",
        entity_id=inc.id,
        details={"title": inc.title, "severity": inc.severity},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(inc)
    return _serialize_incident(inc)


@router.patch("/{incident_id}")
def update_incident(
    incident_id: str,
    payload: IncidentUpdate,
    request: Request,
    current_user: User = Depends(require_roles("emergency_coordinator")),
    db: Session = Depends(get_db),
):
    inc = db.query(EmergencyIncident).filter(EmergencyIncident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")

    if payload.title is not None:
        inc.title = sanitize_text(payload.title, 200)
    if payload.severity is not None:
        inc.severity = payload.severity
    if payload.status is not None:
        inc.status = payload.status
    if payload.affected_population is not None:
        inc.affected_population = payload.affected_population
    if payload.infrastructure_damage is not None:
        inc.infrastructure_damage = sanitize_text(payload.infrastructure_damage, 2000)
    if payload.reported_road_disruptions is not None:
        inc.reported_road_disruptions = [sanitize_untrusted_dict(r) for r in payload.reported_road_disruptions]
    if payload.required_supplies is not None:
        inc.required_supplies = [sanitize_text(s, 60) for s in payload.required_supplies]

    record_audit_log(
        db,
        actor_user=current_user,
        actor_role=current_user.role.name if current_user.role else "emergency_coordinator",
        action="incident_updated",
        entity_type="emergency_incident",
        entity_id=inc.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(inc)
    return _serialize_incident(inc)
