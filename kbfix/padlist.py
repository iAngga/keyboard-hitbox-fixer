"""Game controllers in the order DirectInput lists them, which is the order FBNeo numbers them
(Controller 0, 1, ...). Names are what Windows reports, for example "8BitDo Ultimate 2C" or
"Controller (XBOX 360 For Windows)" (this app's virtual pads look like the second).
"""
import ctypes
from ctypes import wintypes


class GUID(ctypes.Structure):
    _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD), ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]


class DIDEVICEINSTANCEW(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("guidInstance", GUID), ("guidProduct", GUID),
                ("dwDevType", wintypes.DWORD), ("tszInstanceName", wintypes.WCHAR * 260),
                ("tszProductName", wintypes.WCHAR * 260), ("guidFFDriver", GUID),
                ("wUsagePage", wintypes.WORD), ("wUsage", wintypes.WORD)]


IID_IDirectInput8W = GUID(0xBF798031, 0x483A, 0x4DA2, (ctypes.c_ubyte * 8)(0xAA, 0x99, 0x5D, 0x64, 0xED, 0x36, 0x97, 0x00))
DI8DEVCLASS_GAMECTRL, DIEDFL_ATTACHEDONLY = 4, 1
ENUM_CB = ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.POINTER(DIDEVICEINSTANCEW), ctypes.c_void_p)


def controllers():
    """[name, ...] of attached game controllers, in FBNeo's order. [] if DirectInput is unavailable."""
    names = []
    try:
        di8 = ctypes.WinDLL("dinput8")
        obj = ctypes.c_void_p()
        k32 = ctypes.WinDLL("kernel32")
        k32.GetModuleHandleW.restype = ctypes.c_void_p
        hinst = k32.GetModuleHandleW(None)
        di8.DirectInput8Create.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p,
                                           ctypes.c_void_p]
        if di8.DirectInput8Create(hinst, 0x0800, ctypes.byref(IID_IDirectInput8W), ctypes.byref(obj), None) != 0:
            return names
        vtbl = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        enum = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.DWORD, ENUM_CB, ctypes.c_void_p,
                                  wintypes.DWORD)(vtbl[4])
        release = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(vtbl[2])

        def on_dev(inst, _ref):
            names.append(inst.contents.tszProductName or inst.contents.tszInstanceName)
            return True

        cb = ENUM_CB(on_dev)
        enum(obj, DI8DEVCLASS_GAMECTRL, cb, None, DIEDFL_ATTACHEDONLY)
        release(obj)
    except OSError:
        pass
    return names
