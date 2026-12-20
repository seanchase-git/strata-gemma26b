"""Keep our own child within the room macOS reports. Never change system settings."""
import ctypes
import signal
import subprocess
import time

MIB = 1 << 20


def budget(wire_limit, wired):
    # System-wide wired pages include other applications. Keep a margin for
    # work that isn't metered by the Metal expert cache and refuse tiny budgets.
    mib = min(7168, (wire_limit - wired)//MIB - 1280)
    if mib < 4864:
        raise RuntimeError("Too little Metal memory available. Close other large models and retry.")
    return mib


def wire_limit():
    try:
        return int(subprocess.check_output(["sysctl", "-n", "vm.global_user_wire_limit"]))
    except (ValueError, subprocess.CalledProcessError) as exc:
        raise RuntimeError("macOS did not report its wired memory limit. Gemma could not start safely.") from exc


def pressure():
    # XNU pressure flags, also used by the Metal balanced allocator.
    value = ctypes.c_int()
    size = ctypes.c_size_t(ctypes.sizeof(value))
    query = getattr(ctypes.CDLL(None), "sysctlbyname", None)
    if query and not query(b"kern.memorystatus_vm_pressure_level", ctypes.byref(value),
                           ctypes.byref(size), None, 0):
        return value.value
    return 0


class Guard:
    def __init__(self):
        import psutil
        self.ps = psutil
        self.limit = wire_limit()
        self.cap = budget(self.limit, psutil.virtual_memory().wired)
        self.low_swap = psutil.swap_memory().used
        self.peak_growth = 0
        self.peak_pressure = 0
        self.last = 0
        self.busy_since = None

    def check(self):
        now = time.monotonic()
        if now - self.last < 1:
            return
        self.last = now
        swap = self.ps.swap_memory().used
        self.low_swap = min(self.low_swap, swap)
        level = pressure()
        self.peak_pressure = max(self.peak_pressure, level)
        self.peak_growth = max(self.peak_growth, swap - self.low_swap)
        if level >= 4:
            raise RuntimeError("Gemma stopped because macOS reported critical memory pressure.")
        room = self.limit - self.ps.virtual_memory().wired
        if room > 384*MIB and swap - self.low_swap < 512*MIB:
            self.busy_since = None
        elif self.busy_since is None:
            self.busy_since = now
        elif now - self.busy_since >= 4:
            raise RuntimeError("Gemma stopped because wired memory is tight or swap grew. Close other large apps and retry.")


def shutdown(proc, grace=6):
    import psutil
    if proc.poll() is not None:
        return
    try:
        children = psutil.Process(proc.pid).children(recursive=True)
    except psutil.NoSuchProcess:
        return
    # PolyStrata gives the engine a separate process group. A second interrupt
    # requests forced cancellation. Only these captured children may be reaped.
    for seconds in (grace, 5):
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(seconds)
            break
        except subprocess.TimeoutExpired:
            pass
    for child in children:
        try:
            if child.is_running():
                child.kill()
        except psutil.NoSuchProcess:
            pass
    if proc.poll() is None:
        proc.kill()
    proc.wait()
