"""Unit tests for Ivy tool helper functions (no Ivy toolchain required)."""

import os
from unittest.mock import MagicMock

import pytest

from serena.tools.ivy_tools import _get_ivy_language_server

REPO_DIR = os.path.join(os.path.dirname(__file__), "../../resources/repos/ivy")


@pytest.mark.ivy
class TestGetIvyLanguageServer:
    """Tests for the _get_ivy_language_server helper."""

    def test_returns_none_when_ls_not_active(self) -> None:
        agent = MagicMock()
        agent.is_using_language_server.return_value = False
        assert _get_ivy_language_server(agent) is None

    def test_returns_none_when_ls_manager_raises(self) -> None:
        agent = MagicMock()
        agent.is_using_language_server.return_value = True
        agent.get_language_server_manager_or_raise.side_effect = RuntimeError("no manager")
        assert _get_ivy_language_server(agent) is None

    def test_returns_none_when_ls_is_wrong_type(self) -> None:
        agent = MagicMock()
        agent.is_using_language_server.return_value = True
        ls_manager = MagicMock()
        ls_manager.get_language_server.return_value = MagicMock()  # not IvyLanguageServer
        agent.get_language_server_manager_or_raise.return_value = ls_manager
        assert _get_ivy_language_server(agent) is None

    def test_returns_ivy_ls_when_available(self) -> None:
        from solidlsp.language_servers.ivy_language_server import IvyLanguageServer

        agent = MagicMock()
        agent.is_using_language_server.return_value = True
        mock_ls = MagicMock(spec=IvyLanguageServer)
        ls_manager = MagicMock()
        ls_manager.get_language_server.return_value = mock_ls
        agent.get_language_server_manager_or_raise.return_value = ls_manager
        assert _get_ivy_language_server(agent) is mock_ls


@pytest.mark.ivy
class TestIvyLaunchEnv:
    """The Ivy server's child receives its workspace root as ``IVY_WORKSPACE_ROOT``."""

    @staticmethod
    def _provider(workspace: str | None):
        from solidlsp.language_servers.ivy_language_server import IvyLanguageServer

        return IvyLanguageServer.DependencyProvider(MagicMock(), "/unused", ivy_workspace=workspace)

    def test_the_repository_root_is_sent_as_ivy_workspace_root(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for var in ("IVY_LSP_WORKSPACE", "IVY_WORKSPACE_ROOT", "IVY_LSP_WORKSPACE_HINT"):
            monkeypatch.delenv(var, raising=False)
        env = self._provider("/repo").create_launch_command_env()
        assert env["IVY_WORKSPACE_ROOT"] == "/repo"
        assert "IVY_LSP_WORKSPACE" not in env

    def test_the_callers_root_wins(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("IVY_LSP_WORKSPACE_HINT", raising=False)
        monkeypatch.setenv("IVY_WORKSPACE_ROOT", "/caller")
        monkeypatch.setenv("IVY_LSP_WORKSPACE", "/retired")
        env = self._provider("/repo").create_launch_command_env()
        assert env["IVY_WORKSPACE_ROOT"] == "/caller"
        assert "IVY_LSP_WORKSPACE" not in env
