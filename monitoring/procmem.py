"""Đọc RAM của tiến trình và của máy — chỉ để GHI LOG chẩn đoán, không bao giờ văng lỗi.

Lý do (16/12/2026): recorder MemoryError khi gộp 1,5 triệu tick trên laptop 15 GB ⇒ lúc 15:00 máy còn rất ít
bộ nhớ cam kết (commit) trống. Cần biết: tiến trình recorder tự phình trong ngày, hay ứng dụng khác chiếm RAM.
Sau đó (cùng ngày) thấy paged pool của nhân 26 GB ⇒ thêm bộ nhớ nhân + số handle để theo dõi rò rỉ theo ngày.
Không dùng psutil (không thêm thư viện): Windows qua ctypes (`K32GetProcessMemoryInfo`, `GlobalMemoryStatusEx`,
`K32GetPerformanceInfo`, `GetProcessHandleCount`),
Linux qua `resource` + `/proc`.
"""
from __future__ import annotations

import sys
from typing import Optional

_MB = 1024 * 1024


def _windows() -> dict:
    import ctypes
    from ctypes import wintypes

    class PMC(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

    class MSX(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
    k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(MSX)]
    k32.GlobalMemoryStatusEx.restype = wintypes.BOOL
    out: dict = {}
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        out.update(rss_mb=pmc.WorkingSetSize // _MB, peak_rss_mb=pmc.PeakWorkingSetSize // _MB,
                   commit_mb=pmc.PagefileUsage // _MB, peak_commit_mb=pmc.PeakPagefileUsage // _MB)
    msx = MSX()
    msx.dwLength = ctypes.sizeof(MSX)
    if k32.GlobalMemoryStatusEx(ctypes.byref(msx)):
        out.update(sys_avail_mb=msx.ullAvailPhys // _MB, sys_commit_avail_mb=msx.ullAvailPageFile // _MB)

    # bộ nhớ nhân + handle: 16/12/2026 laptop có paged pool 26 GB (driver/tiến trình rò rỉ) ⇒ theo dõi mỗi ngày
    class PERF(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("CommitTotal", ctypes.c_size_t), ("CommitLimit", ctypes.c_size_t),
                    ("CommitPeak", ctypes.c_size_t), ("PhysicalTotal", ctypes.c_size_t),
                    ("PhysicalAvailable", ctypes.c_size_t), ("SystemCache", ctypes.c_size_t),
                    ("KernelTotal", ctypes.c_size_t), ("KernelPaged", ctypes.c_size_t),
                    ("KernelNonpaged", ctypes.c_size_t), ("PageSize", ctypes.c_size_t),
                    ("HandleCount", wintypes.DWORD), ("ProcessCount", wintypes.DWORD), ("ThreadCount", wintypes.DWORD)]

    k32.K32GetPerformanceInfo.argtypes = [ctypes.POINTER(PERF), wintypes.DWORD]
    k32.K32GetPerformanceInfo.restype = wintypes.BOOL
    perf = PERF()
    perf.cb = ctypes.sizeof(PERF)
    if k32.K32GetPerformanceInfo(ctypes.byref(perf), perf.cb):
        page = perf.PageSize
        out.update(kernel_paged_mb=perf.KernelPaged * page // _MB, kernel_nonpaged_mb=perf.KernelNonpaged * page // _MB,
                   sys_commit_mb=perf.CommitTotal * page // _MB, sys_commit_limit_mb=perf.CommitLimit * page // _MB,
                   sys_handles=perf.HandleCount)
    k32.GetProcessHandleCount.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k32.GetProcessHandleCount.restype = wintypes.BOOL
    n = wintypes.DWORD()
    if k32.GetProcessHandleCount(k32.GetCurrentProcess(), ctypes.byref(n)):
        out["proc_handles"] = n.value
    return out


def _posix() -> dict:
    import resource
    out: dict = {}
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    out["peak_rss_mb"] = peak // (_MB if sys.platform == "darwin" else 1024)
    try:
        with open("/proc/self/statm") as f:
            import os
            out["rss_mb"] = int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") // _MB
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    out["sys_avail_mb"] = int(line.split()[1]) // 1024
    except OSError:
        pass
    return out


def memory_info() -> dict:
    """{rss_mb, peak_rss_mb, sys_avail_mb} + trên Windows: commit_mb, peak_commit_mb, sys_commit_avail_mb,
    kernel_paged_mb, kernel_nonpaged_mb, sys_commit_mb, sys_commit_limit_mb, sys_handles, proc_handles — thiếu gì bỏ nấy;
    lỗi bất kỳ ⇒ {} (hàm chẩn đoán không được làm hỏng recorder)."""
    try:
        return _windows() if sys.platform == "win32" else _posix()
    except Exception:
        return {}


def memory_summary(info: Optional[dict] = None) -> str:
    info = memory_info() if info is None else info
    if not info:
        return "không đọc được"
    return ", ".join(f"{k}={v}" for k, v in info.items())
