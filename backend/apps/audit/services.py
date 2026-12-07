from typing import Any

from apps.audit.models import AuditLog


def record_audit_log(
    *,
    tenant,
    actor,
    action: str,
    target_type: str,
    target_id: Any,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Create an immutable audit log entry inside the active transaction."""
    return AuditLog.objects.create(
        tenant=tenant,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        actor_email=getattr(actor, "email", "") if actor else "",
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        metadata=metadata or {},
    )
