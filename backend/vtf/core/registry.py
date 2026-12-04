"""Registry of image-family plug-ins, keyed by plug-in name."""

from __future__ import annotations

from vtf.core.plugin import FamilyPlugin

_PLUGINS: dict[str, FamilyPlugin] = {}


def register_plugin(plugin: FamilyPlugin) -> None:
    """Register a plug-in instance under its `name`."""
    if not isinstance(plugin, FamilyPlugin):
        raise TypeError(f"{type(plugin).__name__} does not implement FamilyPlugin")
    if plugin.name in _PLUGINS and _PLUGINS[plugin.name] is not plugin:
        raise ValueError(f"a different plug-in is already registered as {plugin.name!r}")
    _PLUGINS[plugin.name] = plugin


def get_plugin(name: str) -> FamilyPlugin:
    """Return the plug-in registered under `name`."""
    try:
        return _PLUGINS[name]
    except KeyError:
        known = ", ".join(sorted(_PLUGINS)) or "none"
        raise KeyError(f"unknown plug-in {name!r} (registered: {known})") from None
