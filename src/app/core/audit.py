from typing import Any

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from src.app.core.context import get_request_user_id
from src.app.modules.audit.models import AuditLog


def get_object_dict(obj: Any) -> dict[str, Any]:
    """
    Serialize a SQLAlchemy object to a dictionary.
    """
    return {c.key: getattr(obj, c.key) for c in inspect(obj).mapper.column_attrs}


def audit_listener(session: Session, flush_context: Any, instances: Any = None) -> None:
    """
    SQLAlchemy event hook running after flush but before commit.

    Parameters
    ----------
    session : Session
        The current database session.
    flush_context : Any
        Internal SQLAlchemy flush context.
    instances : Any
        List of objects being flushed (deprecated usage, kept for signature compatibility).
    """
    current_user_id = get_request_user_id()

    auditable_objects = []

    # 1. Handle INSERTs
    for obj in session.new:
        if isinstance(obj, AuditLog):
            continue

        auditable_objects.append({
            "action": "CREATE",
            "obj": obj,
            "changes": get_object_dict(obj),
        })

    # 2. Handle UPDATEs
    for obj in session.dirty:
        if isinstance(obj, AuditLog):
            continue

        if not session.is_modified(obj):
            continue

        changes = {}
        attrs = inspect(obj).attrs
        for attr in attrs:
            if attr.history.has_changes():
                changes[attr.key] = {
                    "old": attr.history.deleted[0] if attr.history.deleted else None,
                    "new": attr.history.added[0] if attr.history.added else None,
                }

        if changes:
            auditable_objects.append({
                "action": "UPDATE",
                "obj": obj,
                "changes": changes,
            })

    # 3. Handle DELETEs
    for obj in session.deleted:
        if isinstance(obj, AuditLog):
            continue

        auditable_objects.append({
            "action": "DELETE",
            "obj": obj,
            "changes": get_object_dict(obj),
        })

    # Bulk Insert Audit Logs
    for entry in auditable_objects:
        obj = entry["obj"]
        # Ensure object has an ID (it should after flush)
        if not hasattr(obj, "id"):
            continue

        log_entry = AuditLog(
            actor_id=current_user_id,
            action=entry["action"],
            table_name=obj.__tablename__,
            resource_id=obj.id,
            changes=entry["changes"],
        )
        session.add(log_entry)
