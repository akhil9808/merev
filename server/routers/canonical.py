"""
Canonical Nexora HTTP request route for IMP-012.

This route is a transport boundary only. It delegates request
normalization and execution to the published HTTPAdapter.
"""

from fastapi import APIRouter

from server.dependencies import get_http_adapter


router = APIRouter()


@router.post("/request")
def canonical_request(payload: dict):
    """
    Execute a request through the canonical Nexora API boundary.
    """

    adapter = get_http_adapter()

    return adapter.handle(payload)
