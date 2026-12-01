"""Read the launching terminal's window before SDL activates the animation."""

import ctypes
import os
import plistlib
import subprocess
import sys


def process_ancestors():
    ancestors = {os.getpid(), os.getppid()}
    try:
        result = subprocess.run(["/bin/ps", "-axo", "pid=,ppid="], capture_output=True,
                                text=True, timeout=0.5, check=False)
        parents = dict(tuple(map(int, row.split())) for row in result.stdout.splitlines() if row.strip())
        current = os.getppid()
        while current > 1:
            parent = parents.get(current, 0)
            if parent in ancestors or parent <= 1:
                break
            ancestors.add(parent)
            current = parent
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return ancestors


def macos_window_info():
    """Read window metadata, without taking a screenshot or using Accessibility."""
    graphics = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    foundation = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    graphics.CGWindowListCopyWindowInfo.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    graphics.CGWindowListCopyWindowInfo.restype = ctypes.c_void_p
    foundation.CFPropertyListCreateData.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long,
                                                   ctypes.c_ulong, ctypes.c_void_p]
    foundation.CFPropertyListCreateData.restype = ctypes.c_void_p
    foundation.CFDataGetLength.argtypes = [ctypes.c_void_p]
    foundation.CFDataGetLength.restype = ctypes.c_long
    foundation.CFDataGetBytePtr.argtypes = [ctypes.c_void_p]
    foundation.CFDataGetBytePtr.restype = ctypes.c_void_p
    foundation.CFRelease.argtypes = [ctypes.c_void_p]
    foundation.CFRelease.restype = None
    # On-screen windows, excluding desktop elements; the order is front to back.
    windows = graphics.CGWindowListCopyWindowInfo(1 | 16, 0)
    if not windows:
        return []
    data = None
    try:
        data = foundation.CFPropertyListCreateData(None, windows, 100, 0, None)
        if not data:
            return []
        content = ctypes.string_at(foundation.CFDataGetBytePtr(data), foundation.CFDataGetLength(data))
        return plistlib.loads(content)
    finally:
        if data:
            foundation.CFRelease(data)
        foundation.CFRelease(windows)


def choose_launcher_rect(windows, ancestors):
    candidates = []
    for window in windows:
        bounds = window.get("kCGWindowBounds", {})
        if window.get("kCGWindowLayer", 0) != 0 or window.get("kCGWindowAlpha", 1) <= 0:
            continue
        if bounds.get("Width", 0) < 160 or bounds.get("Height", 0) < 120:
            continue
        rect = tuple(round(bounds[key]) for key in ("X", "Y", "Width", "Height"))
        if window.get("kCGWindowOwnerPID") in ancestors:
            return rect
        candidates.append(rect)
    # If the terminal is not an ancestor (for example a detached shell), the
    # frontmost normal window is the best available launch context.
    return candidates[0] if candidates else None


def launcher_window_rect():
    if sys.platform != "darwin":
        return None
    try:
        return choose_launcher_rect(macos_window_info(), process_ancestors())
    except (OSError, ValueError, KeyError, plistlib.InvalidFileException):
        return None
