"""
MEREV AI OS — Windows Job Object Containment Subsystem.

Provides OS-level process hierarchy containment for child MCP servers on Windows.
When configured with JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, the Windows OS kernel
guarantees that all child processes assigned to the Job Object are terminated
immediately when the managing process exits or crashes.

Gracefully handles non-Windows platforms, nested-job restrictions, and assignment
failures without falsely claiming successful containment.
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Optional, Tuple

logger = logging.getLogger("merev.mcp.windows_job")


class WindowsJobContainment:
    """
    Encapsulates Windows Job Object lifecycle and process binding.
    """

    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000

    def __init__(self) -> None:
        self._is_windows: bool = sys.platform == "win32"
        self._job_handle: Optional[int] = None
        self._contained: bool = False
        self._containment_error: Optional[str] = None

        if self._is_windows:
            self._create_job_object()
        else:
            self._containment_error = f"Platform '{sys.platform}' does not support Windows Job Objects"

    @property
    def is_windows(self) -> bool:
        return self._is_windows

    @property
    def is_contained(self) -> bool:
        """True ONLY if a child process has been successfully assigned to an active Job Object."""
        return self._contained

    @property
    def containment_error(self) -> Optional[str]:
        return self._containment_error

    def _create_job_object(self) -> None:
        """Create and configure a Windows Job Object with KILL_ON_JOB_CLOSE."""
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.windll.kernel32

            # CreateJobObjectW(lpJobAttributes=None, lpName=None)
            kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
            kernel32.CreateJobObjectW.restype = wintypes.HANDLE

            handle = kernel32.CreateJobObjectW(None, None)
            if not handle:
                err = kernel32.GetLastError()
                self._containment_error = f"CreateJobObjectW failed with WinError {err}"
                logger.warning(self._containment_error)
                return

            self._job_handle = handle

            # Set JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE (JobObjectExtendedLimitInformation = 9)
            class IO_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("ReadOperationCount", ctypes.c_uint64),
                    ("WriteOperationCount", ctypes.c_uint64),
                    ("OtherOperationCount", ctypes.c_uint64),
                    ("ReadTransferCount", ctypes.c_uint64),
                    ("WriteTransferCount", ctypes.c_uint64),
                    ("OtherTransferCount", ctypes.c_uint64),
                ]

            class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
                _fields_ = [
                    ("PerProcessUserTimeLimit", ctypes.c_int64),
                    ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t),
                    ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD),
                ]

            class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
                _fields_ = [
                    ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                    ("IoInfo", IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryLimit", ctypes.c_size_t),
                    ("PeakJobMemoryLimit", ctypes.c_size_t),
                ]

            info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            info.BasicLimitInformation.LimitFlags = self.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE

            JobObjectExtendedLimitInformation = 9
            kernel32.SetInformationJobObject.argtypes = [
                wintypes.HANDLE,
                ctypes.c_int,
                ctypes.c_void_p,
                wintypes.DWORD,
            ]
            kernel32.SetInformationJobObject.restype = wintypes.BOOL

            res = kernel32.SetInformationJobObject(
                handle,
                JobObjectExtendedLimitInformation,
                ctypes.byref(info),
                ctypes.sizeof(info),
            )
            if not res:
                err = kernel32.GetLastError()
                self._containment_error = f"SetInformationJobObject failed with WinError {err}"
                logger.warning(self._containment_error)
                self.close()

        except Exception as exc:
            self._containment_error = f"Job Object initialization exception: {exc}"
            logger.warning(self._containment_error)
            self.close()

    def assign_process(self, pid_or_handle: int, is_pid: bool = True) -> Tuple[bool, Optional[str]]:
        """
        Assign a target process to this Job Object.
        If is_pid=True, opens the process handle with PROCESS_SET_QUOTA | PROCESS_TERMINATE.
        Returns (success: bool, error_message: Optional[str]).
        """
        if not self._is_windows:
            self._contained = False
            return False, self._containment_error or "Non-Windows platform"

        if not self._job_handle:
            self._contained = False
            return False, self._containment_error or "Job Object handle is invalid"

        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.windll.kernel32

            proc_handle = None
            need_close_proc = False

            if is_pid:
                # PROCESS_SET_QUOTA (0x0100) | PROCESS_TERMINATE (0x0001)
                PROCESS_SET_QUOTA = 0x0100
                PROCESS_TERMINATE = 0x0001
                desired_access = PROCESS_SET_QUOTA | PROCESS_TERMINATE

                kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
                kernel32.OpenProcess.restype = wintypes.HANDLE

                proc_handle = kernel32.OpenProcess(desired_access, False, pid_or_handle)
                if not proc_handle:
                    err = kernel32.GetLastError()
                    msg = f"OpenProcess({pid_or_handle}) failed with WinError {err}"
                    self._contained = False
                    self._containment_error = msg
                    return False, msg
                need_close_proc = True
            else:
                proc_handle = pid_or_handle

            try:
                kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
                kernel32.AssignProcessToJobObject.restype = wintypes.BOOL

                res = kernel32.AssignProcessToJobObject(self._job_handle, proc_handle)
                if not res:
                    err = kernel32.GetLastError()
                    msg = f"AssignProcessToJobObject failed with WinError {err}"
                    self._contained = False
                    self._containment_error = msg
                    logger.warning(msg)
                    return False, msg

                self._contained = True
                self._containment_error = None
                return True, None

            finally:
                if need_close_proc and proc_handle:
                    kernel32.CloseHandle(proc_handle)

        except Exception as exc:
            msg = f"Exception assigning process to Job Object: {exc}"
            self._contained = False
            self._containment_error = msg
            logger.warning(msg)
            return False, msg

    def close(self) -> None:
        """Close the Job Object handle. Once closed, OS-level containment is released."""
        if self._job_handle:
            try:
                import ctypes
                ctypes.windll.kernel32.CloseHandle(self._job_handle)
            except Exception:
                pass
            self._job_handle = None
        self._contained = False
