"""Keeps this computer from going to sleep while Knut needs it, and tells when it goes to sleep anyway.

It uses the request Windows has for this, as a video player does. It ends with this program, changes no power setting and can
be seen with `powercfg /requests`."""
import ctypes
import logging
import os

log = logging.getLogger("awake")
SYSTEM, SIMPLE, NOTHING = 1, 1, ctypes.c_void_p(-1).value


class _Reason(ctypes.Structure):
    _fields_ = [("version", ctypes.c_ulong), ("flags", ctypes.c_ulong), ("text", ctypes.c_wchar_p), ("rest", ctypes.c_void_p * 2)]


class Awake:
    def __init__(self):
        self.on, self.handle = False, None

    def keep(self, on: bool):
        if on == self.on or os.name != "nt":
            return
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        if self.handle is None:
            k.PowerCreateRequest.restype = ctypes.c_void_p
            h = k.PowerCreateRequest(ctypes.byref(_Reason(0, SIMPLE, "Knut is talking, a timer runs or work goes on")))
            if h in (None, NOTHING):
                return log.warning("Windows took no request to stay awake")
            self.handle = ctypes.c_void_p(h)
        if (k.PowerSetRequest if on else k.PowerClearRequest)(self.handle, SYSTEM):
            self.on = on
            log.info("the computer stays awake" if on else "the computer may sleep again")


class _Subscribe(ctypes.Structure):
    _fields_ = [("call", ctypes.c_void_p), ("context", ctypes.c_void_p)]


def before_sleep(tell):
    """Calls tell() in a thread of Windows' own just before the computer sleeps. Windows waits about two seconds for it."""
    if os.name != "nt":
        return None

    @ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p)
    def happened(_context, what, _more):
        if what == 4:  # PBT_APMSUSPEND
            tell()
        return 0
    s, handle = _Subscribe(ctypes.cast(happened, ctypes.c_void_p), None), ctypes.c_void_p()
    if ctypes.WinDLL("powrprof").PowerRegisterSuspendResumeNotification(2, ctypes.byref(s), ctypes.byref(handle)):
        log.warning("Windows does not tell when it goes to sleep")
    return happened, s, handle  # has to be kept as long as it should work
