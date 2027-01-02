"""Ivy language server integration for the SolidLSP framework."""

import logging
import os
import pathlib
import shutil
import threading
from typing import Any, cast

from solidlsp.ls import LanguageServerDependencyProvider, LanguageServerDependencyProviderSinglePath, SolidLanguageServer
from solidlsp.ls_config import LanguageServerConfig
from solidlsp.lsp_protocol_handler.lsp_types import InitializeParams
from solidlsp.settings import SolidLSPSettings

log = logging.getLogger(__name__)


class IvyLanguageServer(SolidLanguageServer):
    """
    Provides Ivy specific instantiation of the LanguageServer class using ivy_lsp.
    Ivy is a formal verification language used for protocol modeling and verification.
    """

    def __init__(
        self,
        config: LanguageServerConfig,
        repository_root_path: str,
        solidlsp_settings: SolidLSPSettings,
    ):
        """
        Creates an IvyLanguageServer instance. This class is not meant to be
        instantiated directly. Use LanguageServer.create() instead.
        """
        self._diagnostics_store: dict[str, list[dict[str, object]]] = {}
        self._diagnostics_lock = threading.Lock()

        super().__init__(
            config,
            repository_root_path,
            None,
            "ivy",
            solidlsp_settings,
        )

    def send_custom_request(self, method: str, params: dict | None = None) -> dict:
        """Send a custom LSP request (e.g., ivy/verify) to the ivy-lsp server.

        :param method: the custom method name, e.g. "ivy/verify", "ivy/serverStatus"
        :param params: optional parameters dict for the request
        :return: the server's response payload as a dict
        :raises SolidLSPException: if the request returns an error
        :raises RuntimeError: if the server is not started
        """
        if not self.server_started:
            raise RuntimeError("Ivy language server is not started. Cannot send custom request.")
        result = self.server.send_request(method, params)
        if isinstance(result, dict):
            return result
        # send_request may return other PayloadLike types; coerce to dict
        if isinstance(result, list):
            return {"results": result}
        if isinstance(result, bool):
            return {"success": result}
        return {}

    def get_stored_diagnostics(self, uri: str) -> list[dict[str, object]]:
        """Return stored diagnostics for the given URI, or empty list (defensive copy)."""
        with self._diagnostics_lock:
            return list(self._diagnostics_store.get(uri, []))

    def get_all_stored_diagnostics(self) -> dict[str, list[dict[str, object]]]:
        """Return all stored diagnostics keyed by URI (defensive copy)."""
        with self._diagnostics_lock:
            return {uri: list(diags) for uri, diags in self._diagnostics_store.items()}

    def _create_dependency_provider(self) -> LanguageServerDependencyProvider:
        return self.DependencyProvider(
            self._custom_settings,
            self._ls_resources_dir,
            ivy_workspace=self.repository_root_path,
        )

    class DependencyProvider(LanguageServerDependencyProviderSinglePath):
        """Discovers ivy_lsp on PATH and constructs the launch command."""

        def __init__(
            self,
            custom_settings: "SolidLSPSettings.CustomLSSettings",
            ls_resources_dir: str,
            ivy_workspace: str | None = None,
        ):
            super().__init__(custom_settings, ls_resources_dir)
            self._ivy_workspace = ivy_workspace

        def _get_or_install_core_dependency(self) -> str:
            """Locate the ivy_lsp executable on the system PATH.

            Unlike most other language servers in Serena, ivy_lsp is not
            auto-downloaded. It must be installed separately (typically via
            ``pip install ivy-lsp`` or from the panther_ivy package).

            :return: path to the ivy_lsp executable
            :raises FileNotFoundError: if ivy_lsp is not found on PATH
            """
            ivy_lsp_path = shutil.which("ivy_lsp")
            if ivy_lsp_path is None:
                raise FileNotFoundError(
                    "ivy_lsp is not installed or is not in PATH.\n"
                    "Install it via: pip install ivy-lsp\n"
                    "Or from the panther_ivy package: pip install -e '.[lsp]'\n"
                    "After installation, make sure 'ivy_lsp' is available on your PATH."
                )
            log.info(f"Found ivy_lsp at: {ivy_lsp_path}")
            return ivy_lsp_path

        def _create_launch_command(self, core_path: str) -> list[str]:
            """Build the launch command from the discovered ivy_lsp path."""
            return [core_path]

        def create_launch_command_env(self) -> dict[str, str]:
            """Provide environment variables for the ivy_lsp process.

            Sets ``IVY_WORKSPACE_ROOT``, the one name ivy-lsp reads its
            workspace root from, to the repository root path. Also forwards
            include/exclude paths and any explicit workspace env var overrides
            from the current environment.
            """
            include_paths = os.environ.get("IVY_LSP_INCLUDE_PATHS", "")
            exclude_paths = os.environ.get("IVY_LSP_EXCLUDE_PATHS", "submodules,test")
            env: dict[str, str] = {
                "IVY_LSP_INCLUDE_PATHS": include_paths,
                "IVY_LSP_EXCLUDE_PATHS": exclude_paths,
            }
            # Set workspace to repository root path (programmatic default)
            if self._ivy_workspace:
                env["IVY_WORKSPACE_ROOT"] = self._ivy_workspace
            # Caller's environment variables take precedence over programmatic defaults
            for var in ("IVY_WORKSPACE_ROOT", "IVY_LSP_WORKSPACE_HINT"):
                val = os.environ.get(var)
                if val:
                    env[var] = val
            return env

    @staticmethod
    def _get_initialize_params(repository_absolute_path: str) -> InitializeParams:
        """
        Returns the initialize params for the Ivy Language Server.
        """
        root_uri = pathlib.Path(repository_absolute_path).as_uri()
        initialize_params = {
            "locale": "en",
            "capabilities": {
                "textDocument": {
                    "synchronization": {
                        "didSave": True,
                        "dynamicRegistration": True,
                    },
                    "completion": {
                        "dynamicRegistration": True,
                        "completionItem": {"snippetSupport": True},
                    },
                    "definition": {"dynamicRegistration": True},
                    "references": {"dynamicRegistration": True},
                    "documentSymbol": {
                        "dynamicRegistration": True,
                        "hierarchicalDocumentSymbolSupport": True,
                        "symbolKind": {"valueSet": list(range(1, 27))},
                    },
                    "hover": {
                        "dynamicRegistration": True,
                        "contentFormat": ["markdown", "plaintext"],
                    },
                },
                "workspace": {
                    "workspaceFolders": True,
                    "didChangeConfiguration": {"dynamicRegistration": True},
                    "symbol": {"dynamicRegistration": True},
                },
            },
            "processId": os.getpid(),
            "rootPath": repository_absolute_path,
            "rootUri": root_uri,
            "workspaceFolders": [
                {
                    "uri": root_uri,
                    "name": os.path.basename(repository_absolute_path),
                }
            ],
        }
        return cast(InitializeParams, initialize_params)

    def _start_server(self) -> None:
        """
        Starts the Ivy Language Server and waits for it to be ready.
        """

        def register_capability_handler(params: dict) -> None:
            log.debug("ivy_lsp requested client/registerCapability: %s", params)
            return

        def window_log_message(msg: dict) -> None:
            log.info(f"LSP: window/logMessage: {msg}")

        def do_nothing(params: dict) -> None:
            return

        def store_diagnostics(params: Any) -> None:
            """Capture publishDiagnostics notifications for later querying."""
            if not isinstance(params, dict):
                log.warning(
                    "Received non-dict publishDiagnostics params (type=%s), ignoring.",
                    type(params).__name__,
                )
                return
            uri = params.get("uri", "")
            if not uri:
                log.warning("Received publishDiagnostics with empty URI, ignoring.")
                return
            diags = params.get("diagnostics", [])
            with self._diagnostics_lock:
                self._diagnostics_store[uri] = diags
            log.debug(f"Stored {len(diags)} diagnostics for {uri}")

        self.server.on_request("client/registerCapability", register_capability_handler)
        self.server.on_notification("window/logMessage", window_log_message)
        self.server.on_notification("$/progress", do_nothing)
        self.server.on_notification("textDocument/publishDiagnostics", store_diagnostics)

        log.info("Starting ivy_lsp server process")
        self.server.start()
        initialize_params = self._get_initialize_params(self.repository_root_path)

        log.info("Sending initialize request from LSP client to ivy_lsp server and awaiting response")
        init_response = self.server.send.initialize(initialize_params)
        log.debug(f"Received initialize response from ivy_lsp server: {init_response}")

        capabilities = init_response.get("capabilities", {})
        if "textDocumentSync" not in capabilities:
            raise RuntimeError(
                "ivy_lsp did not report textDocumentSync capability. Check that ivy_lsp is correctly installed and up to date."
            )

        for cap_name in [
            "completionProvider",
            "definitionProvider",
            "referencesProvider",
            "documentSymbolProvider",
            "workspaceSymbolProvider",
            "hoverProvider",
        ]:
            if cap_name in capabilities:
                log.info(f"ivy_lsp supports {cap_name}")
            else:
                log.warning(f"ivy_lsp does not report {cap_name}")

        self.server.notify.initialized({})
        log.info("Ivy language server initialization complete")
