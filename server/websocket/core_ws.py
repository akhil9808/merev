import asyncio
from fastapi import APIRouter
from fastapi import WebSocket

from server.bridge_instance import (
    bridge
)

router = APIRouter()

@router.websocket("/ws/core")
async def core_ws(
    websocket: WebSocket,
):

    await websocket.accept()

    bridge.bind_loop(
        asyncio.get_running_loop()
    )

    bridge.core_clients.add(
        websocket
    )

    try:

        while True:

            await websocket.receive_text()

    except Exception:

        bridge.core_clients.discard(
            websocket
        )
