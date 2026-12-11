from fastapi import APIRouter

from core.observability.execution_map import (
    ExecutionMap
)

router = APIRouter()


@router.get("/execution")
def execution_graph():

    graph = ExecutionMap()

    return graph.load_graph()