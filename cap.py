# lldb 脚本：记录 CCKeyDerivationPBKDF 的调用参数，不中断微信运行
import lldb, os, time

LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pbkdf_hits.log")
KNOWN = {
    "e8b52b48d476aecbda21c6c074b3d111": "message_0.db",
    "ab6a5c224be8029d73c838296b956f68": "session.db",
    "b6959a321175b9c50b43fa0b0e2d717f": "general.db",
}

def _log(s):
    with open(LOG, "a") as f:
        f.write(s + "\n")

def _reg(frame, name):
    v = frame.FindVariable(name) if hasattr(frame, "FindVariable") else None
    # 优先用寄存器表达式
    val = frame.EvaluateObject("$" + name)
    try:
        if val and val.Error().Failed():
            raise RuntimeError(val.Error().GetCString())
        return val.GetValueAsUnsigned()
    except Exception:
        return None

def handler(frame, bp_loc, internal_dict):
    try:
        proc = frame.GetThread().GetProcess()
        tgt = proc.GetTarget()
        x0 = _reg(frame, "x0"); x1 = _reg(frame, "x1"); x2 = _reg(frame, "x2")
        x3 = _reg(frame, "x3"); x4 = _reg(frame, "x4"); x5 = _reg(frame, "x5")
        x6 = _reg(frame, "x6"); x7 = _reg(frame, "x7")
        def rd(addr, n):
            if addr is None or n is None or n == 0 or n > 4096: return b""
            err = lldb.SBError()
            data = tgt.ReadMemory(addr, min(n, 4096), err)
            return bytes(data) if not err.Fail() else b""
        pw   = rd(x1, x2) if x2 and x2 < 4096 else b""
        salt = rd(x3, x4) if x4 and x4 < 256 else b""
        tag = KNOWN.get(salt.hex(), "?")
        _log("HIT t=%s algo=%s pw_len=%s pw=%s salt_len=%s salt=%s rounds=%s out_ptr=%s out_len=%s tag=%s thread=%s" % (
            time.strftime("%H:%M:%S"), x0, x2, pw.hex(), x4, salt.hex(), x5, hex(x6 or 0), x7, tag,
            frame.GetThread().getID()))
    except Exception as e:
        _log("ERR %r" % e)
    return False  # 不中断进程，继续运行

def __lldb_init_module(debugger, internal_dict):
    tgt = debugger.GetSelectedTarget()
    if not tgt:
        print("cap.py: no target yet")
        return
    bp = tgt.BreakpointCreateByName("CCKeyDerivationPBKDF", "")
    if bp and bp.IsValid():
        bp.SetScriptCallbackFunction("cap.handler")
        print("cap.py: breakpoint set on CCKeyDerivationPBKDF")
    else:
        print("cap.py: FAILED to set breakpoint")
