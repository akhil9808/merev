from fastapi import APIRouter

from server.dependencies import (
    get_pipeline
)

router = APIRouter()


@router.get("/state")
def cognition_state():

    pipeline = get_pipeline()

    return {
        "status": "ready",
        "pipeline": str(
            type(pipeline)
        ),
    }