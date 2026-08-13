import uuid
from app.core.database import get_db
from app.models import Event

def log_event(user_id, action, resource_type, resource_id=None, details=None, ip=None):
    try:
        with get_db() as db:
            event = Event(
                id=str(uuid.uuid4()),
                user_id=user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                details=str(details) if details else None,
                ip_address=ip,
            )
            db.add(event)
            db.commit()
    except Exception as e:
        print(f"Failed to log event: {e}")