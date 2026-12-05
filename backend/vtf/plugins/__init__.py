"""Image-family plug-ins."""

from __future__ import annotations

from vtf.core.registry import _PLUGINS, register_plugin


def load_plugins() -> None:
    """Register every built-in family plug-in (safe to call more than once)."""
    from vtf.plugins.charts.plugin import ChartsPlugin
    from vtf.plugins.spatial.plugin import SpatialPlugin

    if "charts" not in _PLUGINS:
        register_plugin(ChartsPlugin())
    if "spatial" not in _PLUGINS:
        register_plugin(SpatialPlugin())
