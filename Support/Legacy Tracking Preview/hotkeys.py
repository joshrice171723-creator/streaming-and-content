"""Register four configurable expression shortcuts on Windows."""

import ctypes
from ctypes import wintypes
import json
import sys
from threading import Event, Thread


def register(keys):
    user = ctypes.WinDLL("user32", use_last_error=True)
    message = wintypes.MSG()
    registered = {}
    for number, (name, key) in enumerate(keys.items(), 1):
        code = 0x70 + int(key[1:]) - 1
        # Alt + Shift and no repeat while held.
        if user.RegisterHotKey(None, number, 0x4005, code):
            registered[number] = name
    stop = Event()
    Thread(target=lambda: (sys.stdin.buffer.read(), stop.set()), daemon=True).start()
    print(json.dumps({"registered": list(registered.values())}), flush=True)
    try:
        while not stop.is_set():
            while user.PeekMessageW(ctypes.byref(message), None, 0x0312, 0x0312, 1):
                name = registered.get(message.wParam)
                if name:
                    print(json.dumps({"expression": name}), flush=True)
            stop.wait(.025)
    finally:
        for number in registered:
            user.UnregisterHotKey(None, number)


if __name__ == "__main__":
    register(json.loads(sys.argv[1]))
