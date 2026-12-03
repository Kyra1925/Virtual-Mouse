"""Single-instance application guard for Windows desktop builds."""

from __future__ import annotations

import ctypes
import os
from types import TracebackType

_ERROR_ALREADY_EXISTS = 183


class SingleInstanceLock:
    """Prevents multiple simultaneous instances using a named Windows mutex."""

    def __init__(self, name: str = "Local\\VirtualMouse_SingleInstance_Mutex") -> None:
        self.name = name
        self._handle: int | None = None

    def acquire(self) -> bool:
        """Attempt to acquire the single-instance lock. Return True if acquired."""
        if os.name != "nt":
            return True
        if self._handle is not None:
            return True

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.CreateMutexW(None, False, self.name)
        last_error = ctypes.get_last_error()
        if not handle:
            return True
        if last_error == _ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            return False
        self._handle = int(handle)
        return True

    def release(self) -> None:
        """Release the mutex handle if held."""
        if os.name == "nt" and self._handle is not None:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CloseHandle(ctypes.c_void_p(self._handle))
            self._handle = None

    def __enter__(self) -> SingleInstanceLock:
        self.acquire()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.release()
