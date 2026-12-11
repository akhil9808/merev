from fastapi import APIRouter

from core.observability.event_trace import (
    EventTrace
)

router = APIRouter()


@router.get("/")
def list_events():

    trace = EventTrace()

    return trace.list_events()