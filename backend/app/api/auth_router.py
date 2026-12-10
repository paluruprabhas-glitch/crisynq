import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.models.db_models import Role, User
from app.schemas.api_schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UserRoleUpdate,
)
from app.security.auth import (
    create_access_token,
    get_client_ip,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.security.guardrails import sanitize_text
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/api/auth", tags=["Authentication & RBAC"])


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.name if user.role else "field_responder",
        "role_display_name": user.role.display_name if user.role else "Field Responder",
        "organization": user.organization,
        "phone": user.phone,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    # Prevent public self-registration as super_admin
    requested_role = payload.role_name
    if requested_role == "super_admin":
        requested_role = "field_responder"

    role = db.query(Role).filter(Role.name == requested_role).first()
    if not role:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid role specified")

    user = User(
        email=payload.email.lower(),
        full_name=sanitize_text(payload.full_name, 150),
        password_hash=hash_password(payload.password),
        role_id=role.id,
        organization=sanitize_text(payload.organization, 150),
        phone=sanitize_text(payload.phone or "", 40) or None,
        is_active=True,
    )
    db.add(user)
    db.flush()
    record_audit_log(
        db,
        actor_user=user,
        actor_role=role.name,
        action="user_registered",
        entity_type="user",
        entity_id=user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.email, role.name)
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(user)}


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    user.last_login_at = datetime.now(timezone.utc)
    role_name = user.role.name if user.role else "field_responder"
    record_audit_log(
        db,
        actor_user=user,
        actor_role=role_name,
        action="user_login",
        entity_type="user",
        entity_id=user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()

    token = create_access_token(user.id, user.email, role_name)
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(user)}


@router.post("/logout")
def logout(request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    record_audit_log(
        db,
        actor_user=current_user,
        actor_role=current_user.role.name if current_user.role else "unknown",
        action="user_logout",
        entity_type="user",
        entity_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"status": "logged_out"}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Generate a time-limited password reset token without leaking account existence."""
    settings = get_settings()
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user:
        return {"message": "If an account exists for that email, a password reset token has been generated."}
    token = secrets.token_urlsafe(24)
    user.reset_token = token
    user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
    db.commit()
    resp: dict[str, str] = {"message": "Password reset token issued (valid 30 minutes)."}
    if settings.APP_ENV != "production":
        resp["demo_reset_token"] = token
    return resp


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    """Verify reset token in constant time and rotate account password."""
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if (
        not user
        or not user.reset_token
        or not hmac.compare_digest(user.reset_token, payload.reset_token)
        or not user.reset_token_expires_at
        or user.reset_token_expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc)
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token")

    user.password_hash = hash_password(payload.new_password)
    user.reset_token = None
    user.reset_token_expires_at = None
    db.commit()
    return {"status": "password_reset_success"}


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return _serialize_user(current_user)


@router.get("/users")
def list_users(
    _admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [_serialize_user(u) for u in users]


@router.patch("/users/{user_id}/role")
def update_user_role(
    user_id: str,
    payload: UserRoleUpdate,
    admin: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    """Update a user's RBAC role or active flag while preventing self-lockout."""
    if user_id == admin.id and (not payload.is_active or payload.role_name != "super_admin"):
        raise HTTPException(status_code=400, detail="Super Administrator cannot deactivate or demote themselves.")
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not role:
        raise HTTPException(status_code=400, detail="Invalid role")

    target.role_id = role.id
    target.is_active = payload.is_active
    record_audit_log(
        db,
        actor_user=admin,
        actor_role="super_admin",
        action="user_role_updated",
        entity_type="user",
        entity_id=target.id,
        details={"role": payload.role_name, "is_active": payload.is_active},
    )
    db.commit()
    db.refresh(target)
    return _serialize_user(target)
