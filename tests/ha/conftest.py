"""Compatibility shim for the HA test plugin's unrelated Bluetooth fixture.

The plugin still mocks habluetooth.util.recover_adapter, which is absent
in newer habluetooth versions. Pet Guardian does not call that API.
Restore a mockable test-only symbol only when the installed API lacks it;
the HA config-entry setup/unload test itself is unchanged.
"""
from unittest.mock import AsyncMock

from habluetooth import util

if not hasattr(util, "recover_adapter"):
    util.recover_adapter = AsyncMock()
