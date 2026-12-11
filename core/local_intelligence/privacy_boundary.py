"""
MEREV Local-Only Intelligence Architecture — Privacy Boundary Enforcement.

Phase 4.5 Core Invariant:
MEREV is strictly LOCAL ONLY — FULLY INDEPENDENT.
Remote AI APIs, cloud inference providers, and silent transmission of prompts,
memory, or local data to external AI services are strictly prohibited at the
architectural boundary.
"""

from __future__ import annotations

import ipaddress
import re
from typing import Sequence
from urllib.parse import urlparse


class ProhibitedRemoteInferenceError(RuntimeError):
    """
    Raised when an attempt is made to configure, route, or execute an AI inference
    call to an external or cloud provider.
    """
    pass


# Domains and domain patterns explicitly blocked for AI inference
PROHIBITED_CLOUD_AI_DOMAINS: tuple[str, ...] = (
    "openai.com",
    "api.openai.com",
    "anthropic.com",
    "api.anthropic.com",
    "claude.ai",
    "googleapis.com",
    "generativelanguage.googleapis.com",
    "ai.google.dev",
    "gemini.google.com",
    "cohere.ai",
    "api.cohere.ai",
    "mistral.ai",
    "api.mistral.ai",
    "together.xyz",
    "api.together.xyz",
    "groq.com",
    "api.groq.com",
    "replicate.com",
    "api.replicate.com",
    "deepseek.com",
    "api.deepseek.com",
    "huggingface.co",
    "api-inference.huggingface.co",
    "azure.com",
    "openai.azure.com",
    "aws.amazon.com",
    "bedrock-runtime",
    "perplexity.ai",
    "openrouter.ai",
)

ALLOWED_LOOPBACK_HOSTNAMES: tuple[str, ...] = (
    "localhost",
    "127.0.0.1",
    "::1",
    "0.0.0.0",
)

ALLOWED_LOCAL_HOSTNAMES: tuple[str, ...] = ALLOWED_LOOPBACK_HOSTNAMES


def is_loopback_ip_address(ip_str: str) -> bool:
    """
    Return True if ip_str is strictly a loopback or unspecified address.
    """
    try:
        ip = ipaddress.ip_address(ip_str)
        return ip.is_loopback or ip.is_unspecified
    except ValueError:
        return False


def is_local_ip_address(ip_str: str) -> bool:
    """
    Return True if ip_str is a loopback, private LAN, or link-local IP address.
    """
    try:
        ip = ipaddress.ip_address(ip_str)
        return ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_unspecified
    except ValueError:
        return False


def validate_local_endpoint(endpoint: str, allow_private_lan: bool = False) -> bool:
    """
    Validate that an inference endpoint is strictly local.

    By default (allow_private_lan=False), only loopback endpoints (127.0.0.1, localhost, ::1)
    are permitted. Private LAN addresses (192.168.*, 10.*, .local) require explicit
    allow_private_lan=True opt-in.

    Returns True if the endpoint is confirmed local according to policy.
    Raises ProhibitedRemoteInferenceError if the endpoint points to a cloud AI provider,
    an external public domain, or an unauthorized private LAN host.
    """
    if not isinstance(endpoint, str) or not endpoint.strip():
        raise ProhibitedRemoteInferenceError(
            "Inference endpoint must be a non-empty string."
        )

    endpoint_clean = endpoint.strip()

    # Prepend scheme if missing for urlparse
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+-.]*://", endpoint_clean):
        parsed = urlparse(f"http://{endpoint_clean}")
    else:
        parsed = urlparse(endpoint_clean)

    hostname = (parsed.hostname or "").lower().strip()
    if not hostname:
        raise ProhibitedRemoteInferenceError(
            f"Cannot extract hostname from inference endpoint: {endpoint}"
        )

    # 1. Check prohibited cloud AI domains (strictly blocked under all circumstances)
    for blocked_domain in PROHIBITED_CLOUD_AI_DOMAINS:
        if hostname == blocked_domain or hostname.endswith(f".{blocked_domain}"):
            raise ProhibitedRemoteInferenceError(
                f"[MEREV Privacy Boundary] Cloud AI inference is strictly prohibited: '{hostname}'. "
                f"MEREV operates exclusively in LOCAL-ONLY mode."
            )

    # 2. Check loopback hostnames (always permitted)
    if hostname in ALLOWED_LOOPBACK_HOSTNAMES or is_loopback_ip_address(hostname):
        return True

    # 3. Check private LAN domains (.local / .lan) or private IP addresses
    is_lan_domain = hostname.endswith(".local") or hostname.endswith(".lan")
    is_lan_ip = is_local_ip_address(hostname)

    if is_lan_domain or is_lan_ip:
        if allow_private_lan:
            return True
        raise ProhibitedRemoteInferenceError(
            f"[MEREV Privacy Boundary] Private LAN AI endpoint '{hostname}' requires explicit opt-in "
            f"(allow_private_lan=True). Local inference defaults strictly to loopback (127.0.0.1, localhost, ::1)."
        )

    # If it is not loopback or authorized LAN, reject it as external/public
    raise ProhibitedRemoteInferenceError(
        f"[MEREV Privacy Boundary] External/public AI endpoint '{hostname}' is not permitted. "
        f"MEREV requires local inference (e.g. localhost, 127.0.0.1, or private LAN with opt-in)."
    )


def assert_local_inference_only(
    endpoint_or_config: str | dict,
    allow_private_lan: bool = False,
) -> None:
    """
    Assert that the provided endpoint or provider configuration is strictly local.
    """
    if isinstance(endpoint_or_config, str):
        validate_local_endpoint(endpoint_or_config, allow_private_lan=allow_private_lan)
    elif isinstance(endpoint_or_config, dict):
        host = (
            endpoint_or_config.get("host")
            or endpoint_or_config.get("base_url")
            or endpoint_or_config.get("endpoint")
            or endpoint_or_config.get("url")
            or ""
        )
        lan_opt = bool(endpoint_or_config.get("allow_private_lan", allow_private_lan))
        if host:
            validate_local_endpoint(str(host), allow_private_lan=lan_opt)


import urllib.request


class SafeLocalRedirectHandler(urllib.request.HTTPRedirectHandler):
    """
    Redirect handler preventing SSRF by validating all redirect locations
    against the local privacy boundary before following.
    """

    def __init__(self, allow_private_lan: bool = False):
        super().__init__()
        self.allow_private_lan = allow_private_lan

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Validate target redirect URL against local boundary
        validate_local_endpoint(newurl, allow_private_lan=self.allow_private_lan)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def build_safe_local_opener(allow_private_lan: bool = False) -> urllib.request.OpenerDirector:
    """
    Build an OpenerDirector configured for safe local-only HTTP communication:
    1. Intercepts and validates redirects against the privacy boundary.
    2. Disables external proxy forwarding (ProxyHandler({})) to prevent proxy SSRF.
    """
    handlers = [
        urllib.request.ProxyHandler({}),
        SafeLocalRedirectHandler(allow_private_lan=allow_private_lan),
    ]
    return urllib.request.build_opener(*handlers)


__all__ = [
    "ProhibitedRemoteInferenceError",
    "PROHIBITED_CLOUD_AI_DOMAINS",
    "ALLOWED_LOOPBACK_HOSTNAMES",
    "ALLOWED_LOCAL_HOSTNAMES",
    "is_loopback_ip_address",
    "is_local_ip_address",
    "validate_local_endpoint",
    "assert_local_inference_only",
    "SafeLocalRedirectHandler",
    "build_safe_local_opener",
]
