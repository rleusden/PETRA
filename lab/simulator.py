"""Offline protocol fixture. Echo input audio, never contact Tuya."""

import os, sys, struct, time
from pathlib import Path

fd = os.fdopen(int(os.environ["PETRA_FD"]), "wb", buffering=0)


def send(kind, b=b""):
    fd.write(struct.pack(">cI", kind.encode(), len(b)) + b)


send("R")
i = 0
while sys.stdin.buffer.read(1) == b"T":
    i += 1
    send("U")
    time.sleep(0.12)
    send("A", f"Simulatie • fragment {i}".encode())
    send("S", b"Offline ")
    send("D", b"echo van ")
    send("Z", str(i).encode())
    send("B")
    send("P", Path(os.environ["PETRA_PCM"]).read_bytes())
    send("E")
