"""Only the current Windows user can use the local generic credential.
DEEPSEEK_API_KEY can also be supplied by the launching process."""
import os
import sys
import ctypes as c
from ctypes import wintypes as w
from getpass import getpass

# Provider-specific key slot. Never reuse a token issued by another gateway.
TARGET = "Tuntun12/api.deepseek.com/deepseek-flash"


class _Cred(c.Structure):
    _fields_ = [("Flags", w.DWORD), ("Type", w.DWORD), ("TargetName", w.LPWSTR),
                ("Comment", w.LPWSTR), ("LastWritten", w.FILETIME),
                ("CredentialBlobSize", w.DWORD), ("CredentialBlob", c.c_void_p),
                ("Persist", w.DWORD), ("AttributeCount", w.DWORD),
                ("Attributes", c.c_void_p), ("TargetAlias", w.LPWSTR), ("UserName", w.LPWSTR)]


def read_key():
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if key:
        return key
    if os.name != "nt":
        return ""
    api = c.WinDLL("advapi32", use_last_error=True)
    cred = c.POINTER(_Cred)()
    if not api.CredReadW(TARGET, 1, 0, c.byref(cred)):
        return ""
    try:
        item = cred.contents
        return c.string_at(item.CredentialBlob, item.CredentialBlobSize).decode("ascii").strip()
    finally:
        api.CredFree(cred)


def configure():
    if os.name != "nt":
        sys.exit("请通过运行环境提供 DEEPSEEK_API_KEY。")
    api = c.WinDLL("advapi32", use_last_error=True)
    if "--remove" in sys.argv:
        if not api.CredDeleteW(TARGET, 1, 0) and c.get_last_error() != 1168:
            sys.exit("未能移除本地凭据。")
        print("已移除本地凭据，请重启豚豚服务。")
        return
    key = getpass("DeepSeek API key (hidden): ").strip()
    if len(key) < 10 or not key.isascii() or not key.isprintable() or " " in key:
        sys.exit("密钥格式不正确。")
    buf = c.create_string_buffer(key.encode("ascii"))
    cred = _Cred(Type=1, TargetName=TARGET, CredentialBlobSize=len(key),
                 CredentialBlob=c.cast(buf,c.c_void_p), Persist=2, UserName="Tuntun12")
    if not api.CredWriteW(c.byref(cred), 0):
        sys.exit("保存失败，错误码：" + str(c.get_last_error()))
    print("凭据已写入当前用户的 Windows 凭据管理器。重启豚豚服务后生效。")


if __name__ == "__main__":
    configure()
