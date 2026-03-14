"""Tests for adapter selection via get_adapter() and config flag."""

import os
import unittest.mock

import pytest

from brain_core.reminders.adapter import get_adapter
from brain_core.reminders.mock_adapter import MockRemindersAdapter


# ---------------------------------------------------------------------------
# get_adapter factory
# ---------------------------------------------------------------------------


def test_get_adapter_mock_true_returns_mock():
    adapter = get_adapter(mock=True)
    assert isinstance(adapter, MockRemindersAdapter)


def test_get_adapter_default_is_mock():
    adapter = get_adapter()
    assert isinstance(adapter, MockRemindersAdapter)


def test_get_adapter_mock_false_returns_applescript_adapter():
    """When mock=False, AppleScriptRemindersAdapter should be returned."""
    from brain_core.reminders.applescript_adapter import AppleScriptRemindersAdapter
    adapter = get_adapter(mock=False)
    assert isinstance(adapter, AppleScriptRemindersAdapter)


# ---------------------------------------------------------------------------
# BRAINDOCK_REMINDERS_MOCK env var
# ---------------------------------------------------------------------------


def test_settings_reminders_mock_default_true():
    """Default value of reminders_mock should be True."""
    # Re-import Settings with env cleared to ensure default
    with unittest.mock.patch.dict(os.environ, {}, clear=False):
        os.environ.pop("BRAINDOCK_REMINDERS_MOCK", None)
        # Re-evaluate Settings
        import importlib
        import brain_core.config as cfg_module
        importlib.reload(cfg_module)
        assert cfg_module.settings.reminders_mock is True


def test_settings_reminders_mock_false_when_env_set():
    """BRAINDOCK_REMINDERS_MOCK=false should set reminders_mock to False."""
    with unittest.mock.patch.dict(os.environ, {"BRAINDOCK_REMINDERS_MOCK": "false"}):
        import importlib
        import brain_core.config as cfg_module
        importlib.reload(cfg_module)
        assert cfg_module.settings.reminders_mock is False


def test_settings_vector_store_disabled_by_default():
    with unittest.mock.patch.dict(os.environ, {}, clear=False):
        os.environ.pop("BRAINDOCK_VECTOR_STORE", None)
        import importlib
        import brain_core.config as cfg_module
        importlib.reload(cfg_module)
        assert cfg_module.settings.vector_store_enabled is False


def test_settings_vector_store_enabled_by_env():
    with unittest.mock.patch.dict(os.environ, {"BRAINDOCK_VECTOR_STORE": "true"}):
        import importlib
        import brain_core.config as cfg_module
        importlib.reload(cfg_module)
        assert cfg_module.settings.vector_store_enabled is True


# ---------------------------------------------------------------------------
# Mock adapter basic round-trip
# ---------------------------------------------------------------------------


def test_mock_adapter_create_and_list():
    adapter = get_adapter(mock=True)
    r = adapter.create_reminder(
        list_name="Goals",
        title="Launch BrainDock",
        brain_id="bd_20260314_xyz",
    )
    assert r.id
    listed = adapter.list_reminders(["Goals"])
    titles = [x.title for x in listed]
    assert "Launch BrainDock" in titles


def test_mock_adapter_complete_removes_from_list():
    adapter = get_adapter(mock=True)
    r = adapter.create_reminder(list_name="Everyday", title="Daily standup")
    adapter.complete_reminder(r.id)
    listed = adapter.list_reminders(["Everyday"])
    assert all(x.id != r.id for x in listed)


def test_mock_adapter_update_changes_title():
    adapter = get_adapter(mock=True)
    r = adapter.create_reminder(list_name="Goals", title="Old title")
    adapter.update_reminder(r.id, title="New title")
    listed = adapter.list_reminders(["Goals"])
    titles = [x.title for x in listed]
    assert "New title" in titles
    assert "Old title" not in titles


# ---------------------------------------------------------------------------
# AppleScript adapter: import does not crash without osascript
# ---------------------------------------------------------------------------


def test_applescript_adapter_importable():
    """The adapter module should import without errors on any platform."""
    from brain_core.reminders.applescript_adapter import AppleScriptRemindersAdapter
    assert AppleScriptRemindersAdapter is not None


def test_applescript_adapter_list_fails_gracefully_without_osascript():
    """Calling list_reminders without real Reminders access should not crash unhandled."""
    import subprocess
    from brain_core.reminders.applescript_adapter import AppleScriptRemindersAdapter

    adapter = AppleScriptRemindersAdapter()
    # On macOS without Reminders permission, osascript may:
    #   - timeout (permission dialog blocked in CI)
    #   - return a non-zero exit code (access denied)
    # On non-macOS, it raises FileNotFoundError.
    # All of these are acceptable; a bare unhandled crash is not.
    try:
        adapter.list_reminders()
    except (RuntimeError, FileNotFoundError, subprocess.TimeoutExpired):
        pass  # expected — no Reminders access in test environment
    except Exception as exc:
        pytest.fail(f"Unexpected exception type: {type(exc).__name__}: {exc}")
