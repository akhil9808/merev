"""
Canonical HTTP composition acceptance tests.

IMP-012 compatibility tests updated for FIX-011.

The HTTP dependency layer must consume the canonical bootstrap
service graph rather than constructing duplicate runtime services.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]

if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))


import server.dependencies as dependencies


class FakeKernel:
    def __init__(self):
        self.container = FakeContainer()


class FakeContainer:
    def __init__(self):
        self.cognitive_pipeline = object()
        self.kernel_interface = object()

    def get(self, name):
        if name == "cognitive_pipeline":
            return self.cognitive_pipeline

        if name == "kernel_interface":
            return self.kernel_interface

        return None


class FakeHTTPAdapter:

    def __init__(
        self,
        kernel_interface,
    ):
        self.kernel_interface = kernel_interface


def clear_cache():

    dependencies.get_kernel.cache_clear()
    dependencies.get_pipeline.cache_clear()
    dependencies.get_http_adapter.cache_clear()


def test_http_composition_is_cached():

    clear_cache()

    fake_kernel = FakeKernel()

    with (
        patch.object(
            dependencies,
            "boot",
            return_value=fake_kernel,
        ),
        patch.object(
            dependencies,
            "HTTPAdapter",
            FakeHTTPAdapter,
        ),
    ):

        first = dependencies.get_http_adapter()
        second = dependencies.get_http_adapter()

        assert first is second

    clear_cache()


def test_http_composition_consumes_canonical_pipeline():

    clear_cache()

    fake_kernel = FakeKernel()

    with patch.object(
        dependencies,
        "boot",
        return_value=fake_kernel,
    ):

        pipeline = dependencies.get_pipeline()

        assert pipeline is (
            fake_kernel.container.get(
                "cognitive_pipeline"
            )
        )

    clear_cache()


def test_http_composition_consumes_canonical_kernel_interface():

    clear_cache()

    fake_kernel = FakeKernel()

    with (
        patch.object(
            dependencies,
            "boot",
            return_value=fake_kernel,
        ),
        patch.object(
            dependencies,
            "HTTPAdapter",
            FakeHTTPAdapter,
        ),
    ):

        adapter = dependencies.get_http_adapter()

        assert isinstance(
            adapter,
            FakeHTTPAdapter,
        )

        assert adapter.kernel_interface is (
            fake_kernel.container.get(
                "kernel_interface"
            )
        )

    clear_cache()


def test_http_composition_does_not_construct_duplicate_services():

    source = (
        Path(
            dependencies.__file__
        ).read_text(
            encoding="utf-8"
        )
    )

    forbidden_constructors = (
        "RuntimeKernel(",
        "MemoryHub(",
        "PlanningEngine(",
        "CognitivePipeline(",
        "TaskEngine(",
        "AgentLoop(",
        "ToolRegistry(",
        "KnowledgeEngine(",
        "RuntimeDispatcher(",
        "KernelInterface(",
    )

    for constructor in forbidden_constructors:

        assert constructor not in source


def test_http_dependency_providers_remain_published():

    assert callable(
        dependencies.get_kernel
    )

    assert callable(
        dependencies.get_pipeline
    )

    assert callable(
        dependencies.get_http_adapter
    )


TESTS = (
    test_http_composition_is_cached,
    test_http_composition_consumes_canonical_pipeline,
    test_http_composition_consumes_canonical_kernel_interface,
    test_http_composition_does_not_construct_duplicate_services,
    test_http_dependency_providers_remain_published,
)


def main():

    passed = 0

    for test in TESTS:

        try:
            test()

        except Exception as exc:

            print(
                f"FAIL: {test.__name__} -> {exc!r}"
            )

            raise

        else:

            passed += 1

            print(
                f"PASS: {test.__name__}"
            )

    print(
        "\nCanonical HTTP composition tests passed: "
        f"{passed}/{len(TESTS)}"
    )


if __name__ == "__main__":
    main()
