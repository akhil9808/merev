from core.capabilities.runtime_profile import RuntimeCapabilityProfile


class FakeCapabilityRegistry:
    def list_capabilities(self):
        return {
            "browser_control": {
                "description": "Playwright browser control",
                "required_permission": "network",
                "health_status": "healthy",
                "reliability": 0.98,
            },
            "desktop_control": {
                "description": "Desktop automation",
                "required_permission": "runtime_control",
                "health_status": "healthy",
                "reliability": 0.91,
            },
        }


class FakeToolRegistry:
    def list_tools(self):
        return {
            "browser_agent": {
                "required_capability": "browser_control",
                "enabled": True,
            },
            "desktop_control": {
                "required_capability": "desktop_control",
                "enabled": True,
            },
        }


class FakePermissions:
    allow_network = True
    allow_runtime_control = False


def test_permission_classification():
    profile = RuntimeCapabilityProfile(
        capability_registry=FakeCapabilityRegistry(),
        tool_registry=FakeToolRegistry(),
        permission_manager=FakePermissions(),
        known_capabilities=(
            "browser_control",
            "desktop_control",
            "voice_input",
        ),
    )

    assert profile.capability_status("browser_control") == "available"
    assert profile.capability_status("desktop_control") == "restricted"
    assert profile.capability_status("voice_input") == "unavailable"


def test_unobserved_capability_is_not_claimed_available():
    profile = RuntimeCapabilityProfile(
        capability_registry=FakeCapabilityRegistry(),
        tool_registry=FakeToolRegistry(),
        known_capabilities=(
            "browser_control",
            "wake_word",
        ),
    )

    records = {
        item["name"]: item
        for item in profile.snapshot()["capabilities"]
    }

    assert records["browser_control"]["status"] == "available"
    assert records["wake_word"]["status"] == "unavailable"


def test_description_is_prompt_usable():
    profile = RuntimeCapabilityProfile(
        capability_registry=FakeCapabilityRegistry(),
        tool_registry=FakeToolRegistry(),
        permission_manager=FakePermissions(),
        known_capabilities=(
            "browser_control",
            "desktop_control",
        ),
    )

    description = profile.describe(max_chars=1200)

    assert "Identity: Nexora" in description
    assert "browser_control" in description
    assert "desktop_control" in description
    assert len(description) <= 1200


def test_missing_services_are_safe():
    profile = RuntimeCapabilityProfile(
        known_capabilities=(
            "browser_control",
            "voice_input",
        )
    )

    assert profile.capability_status("browser_control") == "unavailable"
    assert profile.capability_status("voice_input") == "unavailable"
    assert profile.has_capability("browser_control") is False
