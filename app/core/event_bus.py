"""
Simple in-memory event bus for demonstration.
In production, replace with Redis Pub/Sub, Kafka, or RabbitMQ.
"""
from typing import Dict, List, Callable
from dataclasses import dataclass
from datetime import datetime
import uuid

@dataclass
class Event:
    event_id: str
    event_type: str
    payload: dict
    timestamp: datetime

class EventBus:
    _handlers: Dict[str, List[Callable]] = {}
    _events: List[Event] = []
    
    @classmethod
    def subscribe(cls, event_type: str, handler: Callable):
        if event_type not in cls._handlers:
            cls._handlers[event_type] = []
        cls._handlers[event_type].append(handler)
    
    @classmethod
    def publish(cls, event_type: str, payload: dict):
        event = Event(
            event_id=str(uuid.uuid4()),
            event_type=event_type,
            payload=payload,
            timestamp=datetime.utcnow()
        )
        cls._events.append(event)
        print(f"[EventBus] Event published: {event_type}")
        for handler in cls._handlers.get(event_type, []):
            try:
                handler(event)
            except Exception as e:
                print(f"[EventBus] Handler failed: {e}")
    
    @classmethod
    def get_events(cls, event_type: str = None):
        if event_type:
            return [e for e in cls._events if e.event_type == event_type]
        return cls._events