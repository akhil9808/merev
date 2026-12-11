"""
Nexora MARK-021-A — Runtime Capability Profile.

Read-only runtime self-knowledge facade.
No tool execution, permission mutation, production-memory writes,
or secondary capability registry.
"""

from __future__ import annotations

import platform
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping


KNOWN_MARK_CAPABILITIES = (
    "runtime_self_knowledge",
    "human_confirmation",
    "undo",
    "browser_control",
    "desktop_control",
    "screen_vision",
    "webcam_vision",
    "clipboard_intelligence",
    "file_intelligence",
    "voice_input",
    "voice_output",
    "wake_word",
    "audio_devices",
    "messaging",
    "youtube_control",
    "weather",
    "flight_search",
    "game_control",
    "system_monitoring",
    "proactive_monitoring",
    "remote_dashboard",
    "reminders",
)


@dataclass(frozen=True)
class CapabilityRecord:
    name: str
    status: str
    source: str = "runtime_observation"
    required_permission: str | None = None
    tools: tuple[str, ...] = field(default_factory=tuple)
    health: str | None = None
    reliability: float | None = None
    details: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "source": self.source,
            "required_permission": self.required_permission,
            "tools": list(self.tools),
            "health": self.health,
            "reliability": self.reliability,
            "details": self.details,
        }


class RuntimeCapabilityProfile:
    PROFILE_VERSION = "MARK-021-A.1"

    def __init__(
        self,
        *,
        capability_registry: Any = None,
        tool_registry: Any = None,
        permission_manager: Any = None,
        runtime_context: Any = None,
        known_capabilities: Iterable[str] | None = None,
    ) -> None:
        self.capability_registry = capability_registry
        self.tool_registry = tool_registry
        self.permission_manager = permission_manager
        self.runtime_context = runtime_context
        self.known_capabilities = tuple(
            dict.fromkeys(
                str(x).strip()
                for x in (
                    known_capabilities
                    if known_capabilities is not None
                    else KNOWN_MARK_CAPABILITIES
                )
                if str(x).strip()
            )
        )

    def snapshot(self) -> dict[str, Any]:
        capabilities = self._discover_capabilities()
        tools = self._discover_tools()

        tool_groups: dict[str, list[dict[str, Any]]] = {}
        for tool in tools:
            capability = str(
                tool.get("required_capability")
                or tool.get("capability")
                or ""
            ).strip()
            if capability:
                tool_groups.setdefault(capability, []).append(tool)

        names = set(capabilities)
        names.update(tool_groups)

        records: list[CapabilityRecord] = []

        for name in sorted(names):
            record = capabilities.get(name, {})
            permission = self._permission_state(name, record)

            if permission == "denied":
                status = "restricted"
            elif self._is_disabled(record):
                status = "restricted"
            else:
                status = "available"

            linked_tools = tuple(
                sorted(
                    str(tool.get("name") or tool.get("id") or "")
                    for tool in tool_groups.get(name, [])
                    if str(tool.get("name") or tool.get("id") or "").strip()
                )
            )

            records.append(
                CapabilityRecord(
                    name=name,
                    status=status,
                    required_permission=self._required_permission(
                        name,
                        record,
                    ),
                    tools=linked_tools,
                    health=self._to_text(
                        self._first_value(
                            record,
                            "health_status",
                            "health",
                            "status",
                        )
                    ),
                    reliability=self._to_float(
                        self._first_value(
                            record,
                            "reliability",
                            "reliability_score",
                        )
                    ),
                    details=self._to_text(
                        self._first_value(
                            record,
                            "description",
                            "details",
                            "reason",
                        )
                    ),
                )
            )

        observed = {item.name.lower() for item in records}

        for name in sorted(self.known_capabilities):
            if name.lower() not in observed:
                records.append(
                    CapabilityRecord(
                        name=name,
                        status="unavailable",
                        details=(
                            "No active runtime registration/tool binding "
                            "observed."
                        ),
                    )
                )

        records.sort(key=lambda item: (item.status, item.name))

        return {
            "schema": self.PROFILE_VERSION,
            "identity": {
                "name": "Nexora",
                "type": "local_first_autonomous_ai_os",
                "profile_role": "runtime_self_knowledge",
            },
            "runtime": {
                "os": platform.system(),
                "release": platform.release(),
                "machine": platform.machine(),
                "python": platform.python_version(),
            },
            "capabilities": [item.as_dict() for item in records],
            "permissions": self._permission_summary(),
            "limits": self._limits(records),
        }

    def describe(self, *, max_chars: int = 2400) -> str:
        data = self.snapshot()
        records = data["capabilities"]

        available = [
            item["name"]
            for item in records
            if item["status"] == "available"
        ]
        restricted = [
            item["name"]
            for item in records
            if item["status"] == "restricted"
        ]
        unavailable = [
            item["name"]
            for item in records
            if item["status"] == "unavailable"
        ]

        lines = [
            f"Nexora capability profile {data['schema']}.",
            "Identity: Nexora | type=local_first_autonomous_ai_os.",
            (
                f"Runtime: {data['runtime']['os']} "
                f"{data['runtime']['release']} "
                f"| Python={data['runtime']['python']}."
            ),
            "Available: " + (", ".join(available) or "none"),
            "Restricted: " + (", ".join(restricted) or "none"),
            "Unavailable: " + (", ".join(unavailable) or "none"),
        ]

        if data["limits"]:
            lines.append("Limits: " + "; ".join(data["limits"]))

        text = "\n".join(lines)
        if len(text) <= max_chars:
            return text
        return text[:max_chars - 1] + "…"

    def has_capability(self, name: str) -> bool:
        target = str(name).strip().lower()
        return any(
            item["name"].lower() == target
            and item["status"] == "available"
            for item in self.snapshot()["capabilities"]
        )

    def capability_status(self, name: str) -> str:
        target = str(name).strip().lower()

        for item in self.snapshot()["capabilities"]:
            if item["name"].lower() == target:
                return str(item["status"])

        return "unavailable"

    def _discover_capabilities(self) -> dict[str, dict[str, Any]]:
        raw = self._call_first(
            self.capability_registry,
            (
                "list_capabilities",
                "get_capabilities",
                "all_capabilities",
            ),
        )

        if raw is None and self.capability_registry is not None:
            for attr in (
                "_capabilities",
                "capabilities",
                "_capability_schemas",
            ):
                value = getattr(self.capability_registry, attr, None)
                if value is not None:
                    raw = value
                    break

        return self._normalize_named_records(raw)

    def _discover_tools(self) -> list[dict[str, Any]]:
        raw = self._call_first(
            self.tool_registry,
            (
                "list_tools",
                "get_tools",
                "all_tools",
                "list_available_tools",
            ),
        )

        if raw is None and self.tool_registry is not None:
            for attr in (
                "_tools",
                "tools",
                "_registry",
            ):
                value = getattr(self.tool_registry, attr, None)
                if value is not None:
                    raw = value
                    break

        return self._normalize_tool_records(raw)

    @staticmethod
    def _call_first(obj: Any, names: tuple[str, ...]) -> Any:
        if obj is None:
            return None

        for name in names:
            method = getattr(obj, name, None)
            if not callable(method):
                continue

            try:
                return method()
            except TypeError:
                continue
            except Exception:
                continue

        return None

    @staticmethod
    def _normalize_named_records(
        raw: Any,
    ) -> dict[str, dict[str, Any]]:
        if raw is None:
            return {}

        result: dict[str, dict[str, Any]] = {}

        if isinstance(raw, Mapping):
            for key, value in raw.items():
                name = str(key).strip()
                if not name:
                    continue

                item = (
                    dict(value)
                    if isinstance(value, Mapping)
                    else {"details": str(value)}
                )
                item.setdefault("name", name)
                result[name] = item

            return result

        if isinstance(raw, (list, tuple, set)):
            for value in raw:
                if isinstance(value, Mapping):
                    item = dict(value)
                    name = str(
                        item.get("name")
                        or item.get("capability")
                        or item.get("id")
                        or ""
                    ).strip()
                else:
                    name = str(value).strip()
                    item = {"name": name}

                if name:
                    result[name] = item

        return result

    @staticmethod
    def _normalize_tool_records(
        raw: Any,
    ) -> list[dict[str, Any]]:
        if raw is None:
            return []

        if isinstance(raw, Mapping):
            result = []

            for key, value in raw.items():
                item = (
                    dict(value)
                    if isinstance(value, Mapping)
                    else {"details": str(value)}
                )
                item.setdefault("name", str(key))
                result.append(item)

            return result

        if isinstance(raw, (list, tuple, set)):
            return [
                dict(value)
                if isinstance(value, Mapping)
                else {"name": str(value)}
                for value in raw
            ]

        return []

    def _permission_state(
        self,
        name: str,
        record: Mapping[str, Any],
    ) -> str:
        manager = self.permission_manager

        if manager is None:
            return "unknown"

        required = self._required_permission(name, record)

        if not required:
            return "unknown"

        for attr in (
            f"allow_{required}",
            required,
        ):
            value = getattr(manager, attr, None)

            if isinstance(value, bool):
                return "allowed" if value else "denied"

        registered = getattr(
            manager,
            "_permissions",
            None,
        )

        if isinstance(registered, Mapping):
            values: list[bool] = []

            for profile in registered.values():
                for attr in (
                    f"allow_{required}",
                    required,
                ):
                    value = getattr(profile, attr, None)

                    if isinstance(value, bool):
                        values.append(value)

            if values:
                return "allowed" if any(values) else "denied"

        return "unknown"

    @staticmethod
    def _required_permission(
        name: str,
        record: Mapping[str, Any],
    ) -> str | None:
        explicit = (
            record.get("required_permission")
            or record.get("required_capability")
            or record.get("permission")
        )

        if explicit:
            return str(explicit).strip()

        mapping = {
            "browser_control": "network",
            "web_search": "network",
            "youtube_control": "network",
            "flight_search": "network",
            "weather": "network",
            "messaging": "network",
            "remote_dashboard": "network",
            "desktop_control": "runtime_control",
            "screen_vision": "runtime_control",
            "webcam_vision": "runtime_control",
            "voice_input": "runtime_control",
            "voice_output": "runtime_control",
            "wake_word": "runtime_control",
            "audio_devices": "runtime_control",
            "clipboard_intelligence": "file_read",
            "file_intelligence": "file_read",
            "undo": "file_write",
            "system_monitoring": "runtime_control",
            "proactive_monitoring": "runtime_control",
            "human_confirmation": "runtime_control",
        }

        return mapping.get(name)

    @staticmethod
    def _is_disabled(record: Mapping[str, Any]) -> bool:
        for key in (
            "enabled",
            "active",
            "available",
        ):
            value = record.get(key)

            if isinstance(value, bool):
                return not value

        status = str(
            record.get("status", "")
        ).strip().lower()

        return status in {
            "disabled",
            "inactive",
            "unavailable",
            "offline",
        }

    def _permission_summary(self) -> dict[str, Any]:
        manager = self.permission_manager

        if manager is None:
            return {"state": "not_observed"}

        fields = (
            "allow_tool_execute",
            "allow_network",
            "allow_shell",
            "allow_file_read",
            "allow_file_write",
            "allow_file_delete",
            "allow_memory_read",
            "allow_memory_write",
            "allow_runtime_control",
            "allow_patch_apply",
        )

        result: dict[str, Any] = {}

        for field_name in fields:
            value = getattr(
                manager,
                field_name,
                None,
            )

            if isinstance(value, bool):
                result[field_name] = value

        if not result:
            registered = getattr(
                manager,
                "_permissions",
                None,
            )

            if isinstance(registered, Mapping):
                result["registered_profiles"] = sorted(
                    str(key)
                    for key in registered.keys()
                )

        return {
            "state": "observed",
            **result,
        }

    @staticmethod
    def _limits(
        records: list[CapabilityRecord],
    ) -> list[str]:
        limits: list[str] = []

        if any(
            item.name == "browser_control"
            and item.status == "available"
            for item in records
        ):
            limits.append(
                "Browser/network actions remain governed by "
                "runtime permissions and tool health."
            )

        if any(
            item.name == "desktop_control"
            and item.status == "available"
            for item in records
        ):
            limits.append(
                "Desktop/system actions remain "
                "capability- and permission-scoped."
            )

        if any(
            item.name == "voice_input"
            and item.status == "unavailable"
            for item in records
        ):
            limits.append(
                "No active voice-input binding was observed "
                "in the current runtime."
            )

        if any(
            item.name == "wake_word"
            and item.status == "unavailable"
            for item in records
        ):
            limits.append(
                "No active wake-word binding was observed "
                "in the current runtime."
            )

        return limits

    @staticmethod
    def _first_value(
        record: Mapping[str, Any],
        *keys: str,
    ) -> Any:
        for key in keys:
            value = record.get(key)

            if value is not None and value != "":
                return value

        return None

    @staticmethod
    def _to_text(value: Any) -> str | None:
        if value is None:
            return None
        return str(value)

    @staticmethod
    def _to_float(value: Any) -> float | None:
        if isinstance(value, bool) or value is None:
            return None

        try:
            return float(value)
        except (TypeError, ValueError):
            return None


__all__ = [
    "CapabilityRecord",
    "KNOWN_MARK_CAPABILITIES",
    "RuntimeCapabilityProfile",
]
