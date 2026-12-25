"""Only the deterministic, bounded and zero-cost Foundation fixture."""
from typing import Any


class RetryableError(Exception):
    """A bounded, expected provider failure."""


class MockProvider:
    """No network, external tools or billable operations."""

    def generate(self, brief: str, fixture: str, attempt: int) -> dict[str, Any]:
        if fixture == "always-fail" or (fixture == "fail-first" and attempt == 1):
            raise RetryableError("controlled mock failure")
        return {
            "schema_version": 1,
            "kind": "scene_brief",
            "provider": "mock",
            "estimated_cost_usd": 0,
            "brief": brief,
            "review_checklist": [
                "The interaction is observable without an explanatory popup.",
                "The output can be independently reviewed before integration.",
            ],
        }
