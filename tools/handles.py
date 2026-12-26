"""Count a process's handles by object type (no admin needed). Usage: handles.py PID [seconds]"""
import ctypes, sys, time, collections, threading, os, subprocess
from ctypes import wintypes as W

nt = ctypes.WinDLL("ntdll")
k = ctypes.WinDLL("kernel32", use_last_error=True)

class H(ctypes.Structure):
    _fields_ = [("Object", ctypes.c_void_p), ("Pid", ctypes.c_size_t), ("Handle", ctypes.c_size_t),
                ("Access", W.ULONG), ("Trace", W.USHORT), ("Type", W.USHORT),
                ("Attr", W.ULONG), ("Reserved", W.ULONG)]

def snapshot():
    size = 1 << 22
    while True:
        buf = ctypes.create_string_buffer(size)
        ret = W.ULONG()
        st = nt.NtQuerySystemInformation(64, buf, size, ctypes.byref(ret)) & 0xFFFFFFFF
        if st == 0xC0000004:
            size = max(ret.value + (1 << 20), size * 2)
            continue
        if st:
            raise OSError(hex(st))
        n = ctypes.c_size_t.from_buffer(buf).value
        return (H * n).from_buffer(buf, 2 * ctypes.sizeof(ctypes.c_size_t))

def type_names():
    """Map type index -> name using one handle of each common type that we open ourselves."""
    k.CreateEventW.restype = k.CreateMutexW.restype = k.CreateSemaphoreW.restype = W.HANDLE
    k.OpenProcess.restype = k.CreateFileW.restype = k.CreateFileMappingW.restype = W.HANDLE
    k.CreateThread.restype = k.CreateIoCompletionPort.restype = k.CreateWaitableTimerW.restype = W.HANDLE
    k.GetCurrentProcess.restype = W.HANDLE
    made = {}
    made["Event"] = k.CreateEventW(None, 0, 0, None)
    made["Mutant"] = k.CreateMutexW(None, 0, None)
    made["Semaphore"] = k.CreateSemaphoreW(None, 0, 1, None)
    made["Process"] = k.OpenProcess(0x1000, False, os.getpid())
    made["File"] = k.CreateFileW("NUL", 0x80000000, 3, None, 3, 0, None)
    made["Section"] = k.CreateFileMappingW(W.HANDLE(-1), None, 4, 0, 4096, None)
    made["IoCompletion"] = k.CreateIoCompletionPort(W.HANDLE(-1), None, 0, 0)
    made["Timer"] = k.CreateWaitableTimerW(None, 0, None)
    th = W.HANDLE(); k.OpenThread.restype = W.HANDLE
    made["Thread"] = k.OpenThread(0x0040, False, k.GetCurrentThreadId())
    adv = ctypes.WinDLL("advapi32")
    tok = W.HANDLE(); adv.OpenProcessToken(W.HANDLE(-1), 8, ctypes.byref(tok)); made["Token"] = tok.value
    hk = W.HANDLE(); adv.RegOpenKeyExW(W.HANDLE(0x80000002), "SOFTWARE", 0, 0x20019, ctypes.byref(hk)); made["Key"] = hk.value
    me = os.getpid()
    lookup = {h.Handle: h.Type for h in snapshot() if h.Pid == me}
    return {lookup[v]: name for name, v in made.items() if v in lookup}

pid = int(sys.argv[1])
names = type_names()
def count():
    return collections.Counter(names.get(h.Type, f"type{h.Type}") for h in snapshot() if h.Pid == pid)

a = count()
print("total", sum(a.values()))
for t, c in a.most_common(10):
    print(f"  {t:14} {c}")
if len(sys.argv) > 2:
    secs = int(sys.argv[2]); time.sleep(secs); b = count()
    print(f"change over {secs}s: total {sum(b.values()) - sum(a.values()):+}")
    for t in sorted(set(a) | set(b)):
        if b[t] != a[t]:
            print(f"  {t:14} {b[t] - a[t]:+}")
