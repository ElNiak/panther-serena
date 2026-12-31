"""``SolidLanguageServer._shutdown`` stops the server's children, not only the server.

``_shutdown`` used to call ``process.terminate()`` on the server PID alone. A
language server's children (ivy_lsp's index pool workers, for one) were then
re-parented to PID 1 and lived on; 21 such orphans were found on 2026-10-11.
"""

import os
import signal
import subprocess
import sys
import time
from types import SimpleNamespace

import psutil
import pytest

from solidlsp.ls import SolidLanguageServer
from solidlsp.ls_process import LanguageServerProcess

_PARENT = """
import subprocess, sys, time
child = subprocess.Popen(["sleep", "120"])
print(child.pid, flush=True)
time.sleep(120)
"""


class _BareServer(SolidLanguageServer):
    """Concrete only so it can be created without ``__init__``."""

    def _start_server(self) -> None:
        pass


def _alive(pid: int) -> bool:
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX process tree")
def test_shutdown_stops_the_servers_children() -> None:
    proc = subprocess.Popen([sys.executable, "-c", _PARENT], stdout=subprocess.PIPE, text=True)
    assert proc.stdout is not None
    grandchild = int(proc.stdout.readline())
    server = SimpleNamespace(
        process=proc,
        is_running=lambda: True,
        shutdown=lambda: None,
        _signal_process_tree=lambda process, terminate=True: LanguageServerProcess._signal_process_tree(
            None,  # type: ignore[arg-type]  # the method never reads self
            process,
            terminate,
        ),
    )
    ls = object.__new__(_BareServer)
    ls.server = server  # type: ignore[assignment]

    try:
        ls._shutdown(timeout=5)

        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and _alive(grandchild):
            time.sleep(0.1)
        assert proc.poll() is not None
        assert not _alive(grandchild), "the server's child outlived it"
    finally:
        for pid in (grandchild, proc.pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        proc.stdout.close()
        proc.wait()
