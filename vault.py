"""Local-only credential for this application's one fixed provider."""
import ctypes as ct
from ctypes import wintypes as w
import os
import re

TARGET = "TunTun15/llm.markyin.com/kimi-k3.1-pro"
GENERIC = 1
LOCAL_MACHINE = 2  # Persist in the current user's local Windows credential store.


class Credential(ct.Structure):
    _fields_ = [
        ("Flags", w.DWORD), ("Type", w.DWORD), ("TargetName", w.LPWSTR),
        ("Comment", w.LPWSTR), ("LastWritten", w.FILETIME),
        ("CredentialBlobSize", w.DWORD), ("CredentialBlob", ct.c_void_p),
        ("Persist", w.DWORD), ("AttributeCount", w.DWORD),
        ("Attributes", ct.c_void_p), ("TargetAlias", w.LPWSTR), ("UserName", w.LPWSTR)
    ]


def _api():
    api = ct.WinDLL("advapi32", use_last_error=True)
    api.CredReadW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ct.POINTER(ct.POINTER(Credential))]
    api.CredFree.argtypes = [ct.c_void_p]
    api.CredFree.restype = None
    api.CredWriteW.argtypes = [ct.POINTER(Credential), w.DWORD]
    api.CredDeleteW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD]
    return api


def valid(key):
    return isinstance(key, str) and bool(re.fullmatch(r"[a-zA-Z0-9._~-]{16,512}", key))


def read():
    if os.name != "nt" or os.getenv("TUN_OFFLINE") == "1":
        return ""
    api = _api()
    ptr = ct.POINTER(Credential)()
    if not api.CredReadW(TARGET, GENERIC, 0, ct.byref(ptr)):
        return ""
    try:
        item = ptr.contents
        return ct.string_at(item.CredentialBlob, item.CredentialBlobSize).decode("ascii","ignore")
    finally:
        api.CredFree(ptr)


def save(key):
    if not valid(key):
        raise ValueError("请检查密钥格式，勿包含空格或 Bearer 前缀")
    raw = ct.create_string_buffer(key.encode("ascii"))
    item = Credential(Type=GENERIC, TargetName=TARGET, UserName="TunTun15",
                      CredentialBlobSize=len(key), CredentialBlob=ct.addressof(raw),
                      Persist=LOCAL_MACHINE)
    try:
        if not _api().CredWriteW(ct.byref(item), 0) or read() != key:
            raise ValueError("Windows 凭据保存失败，请检查账户权限")
    finally:
        ct.memset(raw, 0, ct.sizeof(raw))


def clear():
    if read() and not _api().CredDeleteW(TARGET, GENERIC, 0):
        raise ValueError("移除凭据失败")
