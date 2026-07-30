"""Dependency-injected generator registry."""

from __future__ import annotations

from .domains import SUPPORTED_CATEGORIES
from .models import (
    GenerationBlueprint, GenerationDomain, GenerationIntent, GeneratorPlugin,
)


class GeneratorRegistry:
    def __init__(self) -> None:
        self._plugins: dict[GenerationDomain, GeneratorPlugin] = {}

    def register(self, plugin: GeneratorPlugin) -> None:
        if not isinstance(plugin.domain, GenerationDomain):
            raise TypeError("Generator plugin domain is invalid")
        if plugin.domain in self._plugins:
            raise ValueError(f"Duplicate generator domain: {plugin.domain.value}")
        if not plugin.name or not plugin.version or plugin.maximum_complexity <= 0:
            raise ValueError("Generator plugin metadata is invalid")
        self._plugins[plugin.domain] = plugin

    def get(self, domain: GenerationDomain) -> GeneratorPlugin:
        try:
            return self._plugins[domain]
        except KeyError as exc:
            raise ValueError(f"No generator registered for {domain.value}") from exc

    def list_generators(self) -> tuple[GeneratorPlugin, ...]:
        return tuple(self._plugins.values())

    def supports(self, intent: GenerationIntent) -> bool:
        plugin = self._plugins.get(intent.domain)
        return bool(
            plugin and intent.category in plugin.supported_categories
            and intent.category in SUPPORTED_CATEGORIES[intent.domain]
        )

    def build_blueprint(self, intent: GenerationIntent) -> GenerationBlueprint:
        if not self.supports(intent):
            raise ValueError(
                f"Unsupported generation request: "
                f"{intent.domain.value}/{intent.category}"
            )
        plugin = self.get(intent.domain)
        blueprint = plugin.build_blueprint(intent)
        result = plugin.validate_blueprint(blueprint)
        if not result.valid:
            raise ValueError("; ".join(result.violations))
        return blueprint
