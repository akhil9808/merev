import asyncio
from fastapi import APIRouter
from fastapi import WebSocket

from server.bridge_instance import (
    bridge
)

router = APIRouter()

@router.websocket(
    "/ws/observatory"
)
async def observatory_ws(
    websocket: WebSocket,
):

    await websocket.accept()

    bridge.bind_loop(
        asyncio.get_running_loop()
    )

    bridge.observatory_clients.add(
        websocket
    )

    try:

        while True:

            await websocket.receive_text()

    except Exception:

        bridge.observatory_clients.discard(
            websocket
        )
