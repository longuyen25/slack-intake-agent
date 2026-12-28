"""One interface, swappable readers. A provider reads; it never decides team or priority."""
import os

from .base import Provider, ProviderError, Reading, Turn  # noqa: F401


def make_provider(name: str | None = None) -> Provider:
    name = name or os.environ.get("INTAKE_PROVIDER", "offline")
    if name == "offline":
        from .offline import OfflineProvider
        return OfflineProvider()
    if name == "claude":
        from .claude import ClaudeProvider
        return ClaudeProvider()
    raise SystemExit(f"Unknown provider '{name}'. Use 'offline' or 'claude'.")
