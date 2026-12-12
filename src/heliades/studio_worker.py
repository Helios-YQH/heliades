"""Disposable Linux numeric worker. Load trusted development arrays before lockdown."""
import ctypes as C
import json
import math
import resource
import sys

import cv2
import numpy as np
from scipy import ndimage as ndi


def lockdown():
    lib = C.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = C.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [C.c_char_p]
    ctx = C.c_void_p(lib.seccomp_init(0x80000000))  # KILL_PROCESS
    if not ctx:
        raise RuntimeError("seccomp init failed")
    for call in ("read write close fstat brk mmap mremap munmap mprotect madvise "
                 "rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack futex "
                 "clock_gettime clock_getres gettimeofday getpid gettid getrandom "
                 "sched_yield exit exit_group").split():
        nr = lib.seccomp_syscall_resolve_name(call.encode())
        if nr < 0 or lib.seccomp_rule_add(ctx, 0x7fff0000, nr, 0) != 0:
            raise RuntimeError("seccomp rule failed")
    if lib.seccomp_load(ctx):
        raise RuntimeError("seccomp load failed")


def main():
    for limit, cap in ((resource.RLIMIT_AS, 2 << 30), (resource.RLIMIT_CORE, 0),
                       (resource.RLIMIT_CPU, 10), (resource.RLIMIT_FSIZE, 32768)):
        resource.setrlimit(limit, (cap, cap))
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    cv2.GaussianBlur(np.ones((4, 4)), (3, 3), 1)
    code = json.load(sys.stdin)
    with np.load(sys.argv[1], allow_pickle=False) as packet:
        data = {k: packet[k] for k in packet.files}
    env = dict(np=np, cv2=cv2, ndi=ndi, math=math, data=data)
    lockdown()
    try:
        for name in sorted(code, key=lambda k: (k == "main.py", k)):
            exec(compile(code[name], name, "exec"), env)
        raw = json.dumps({"result": env["result"]}, allow_nan=False)
        if len(raw.encode()) > 12000:
            raise ValueError("result too large")
    except BaseException as error:
        raw = json.dumps({"error": type(error).__name__ + ": " + str(error)[:300]})
    sys.stdout.write(raw)
    sys.stdout.flush()
    import os
    os._exit(0)


if __name__ == "__main__":
    main()
