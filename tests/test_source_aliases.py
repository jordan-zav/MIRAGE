"""Checkout-only pre-1.3 module names still reach the canonical API."""

from importlib import import_module


def test_legacy_checkout_aliases_resolve_to_canonical_modules():
    for name in ("adaptive", "ai.parameter_advisor", "cli", "config", "line_core",
                 "pipeline", "raster_backend", "version"):
        assert import_module(name) is import_module(f"mirage.{name}")
    assert import_module("gui").LineamentGUI is import_module("mirage.gui").LineamentGUI
