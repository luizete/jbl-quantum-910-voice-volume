#!/usr/bin/env python3
"""Set the JBL Quantum 910 voice prompt volume through its USB dongle (Windows).

Usage:  python q910_voice.py status|low|mute|restore|0-100 [--dry-run]

Changes a single headset setting: NVKEY 0xF23E (voice prompt volume).
Does not touch the firmware. Unofficial tool, use at your own risk.
"""
import argparse
import ctypes as C
import ctypes.wintypes as W
import queue
import struct
import subprocess
import sys
import threading
import time

KEY = 0xF23E
HEADSET = 0x80              # 0x80 = headset, 0x00 = dongle
READ_NV, WRITE_NV = 0x0A0C, 0x0A01
RESPONSE = 0x5B

# 4 header bytes + 16 volume levels (0 to 100%)
ORIGINAL = bytes.fromhex("100f0f0000272c31363b4144484c5054575a5d64")
PRESETS = {"mute": 0, "low": 39, "restore": 100}


def to_table(percent):
    """Same level everywhere; 100 gives back the original table."""
    return ORIGINAL if percent == 100 else ORIGINAL[:5] + bytes([percent]) * 15


def from_table(value):
    """Volume in percent, or None if the format is not the one we know."""
    if len(value) != 20 or value[:4] != ORIGINAL[:4] or max(value[4:]) > 100:
        return None
    return value[-1]


def parse_action(text):
    if text == "status" or text in PRESETS:
        return text
    if text.isdecimal() and int(text) <= 100:
        return int(text)
    raise argparse.ArgumentTypeError("use status, low, mute, restore or a number from 0 to 100")


k32 = C.WinDLL("kernel32", use_last_error=True)
hid = C.WinDLL("hid", use_last_error=True)
k32.CreateFileW.restype = W.HANDLE
k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID, W.DWORD, W.DWORD, W.HANDLE]
k32.WriteFile.argtypes = [W.HANDLE, C.c_void_p, W.DWORD, C.POINTER(W.DWORD), C.c_void_p]
k32.CloseHandle.argtypes = [W.HANDLE]
hid.HidD_GetInputReport.argtypes = [W.HANDLE, C.c_void_p, W.ULONG]


def find_dongle():
    ps = ("(Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like "
          "'HID\\VID_0ECB&PID_2088&MI_05&COL01*' } | Select-Object -First 1).InstanceId")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    instance = r.stdout.strip()
    if not instance:
        raise SystemExit("Quantum 910 dongle (0ECB:2088) not found.")
    return "\\\\?\\" + instance.lower().replace("\\", "#") + "#{4d1e55b2-f16f-11cf-88cb-001111000030}"


class Headset:
    """Airoha RACE protocol over HID: send in report 0x06, poll responses from report 0x07."""

    def __enter__(self):
        self.h = k32.CreateFileW(find_dongle(), 0xC0000000, 3, None, 3, 0, None)
        if self.h in (None, C.c_void_p(-1).value):
            raise SystemExit(f"Could not open the dongle (error {C.get_last_error()}).")
        self.queue, self.running, self.buf = queue.Queue(), True, {0x00: b"", 0x80: b""}
        self.reader = threading.Thread(target=self._receive, daemon=True)
        self.reader.start()
        time.sleep(0.2)     # drain old responses still held by the dongle
        return self

    def __exit__(self, *_):
        self.running = False
        self.reader.join(1)
        k32.CloseHandle(self.h)

    def _receive(self):
        while self.running:
            b = C.create_string_buffer(64)
            b[0] = 7
            if hid.HidD_GetInputReport(self.h, b, 64) and b.raw[1]:
                d = b.raw
                target = d[2] & 0x80
                self.buf[target] += d[3:3 + d[1]]
                self._split(target)
            else:
                time.sleep(0.004)

    def _split(self, target):
        while True:
            x = self.buf[target]
            i = x.find(b"\x05")
            x = x[i:] if i >= 0 else b""
            self.buf[target] = x
            if len(x) < 6:
                return
            if x[1] not in (0x5A, 0x5B, 0x5C, 0x5D):
                self.buf[target] = x[1:]
                continue
            length, cmd = struct.unpack_from("<HH", x, 2)
            if len(x) < 4 + length:
                return
            self.queue.put((target, x[1], cmd, x[6:4 + length]))
            self.buf[target] = x[4 + length:]

    def request(self, cmd, data, accept=lambda d: True, timeout=1.5):
        while not self.queue.empty():
            self.queue.get()
        race = b"\x05\x5a" + struct.pack("<HH", 2 + len(data), cmd) + data
        packet = (bytes([6, len(race), HEADSET]) + race).ljust(62, b"\0")
        n = W.DWORD()
        if not k32.WriteFile(self.h, packet, 62, C.byref(n), None):
            raise SystemExit(f"Could not send to the dongle (error {C.get_last_error()}).")
        end = time.time() + timeout
        while time.time() < end:
            try:
                target, kind, c, d = self.queue.get(timeout=0.1)
            except queue.Empty:
                continue
            if (target, kind, c) == (HEADSET, RESPONSE, cmd) and accept(d):
                return d
        return None

    def read(self):
        key = struct.pack("<H", KEY)
        d = self.request(READ_NV, key + struct.pack("<H", 1000), lambda d: d[1:3] == key)
        if d is None:
            raise SystemExit("No response. Is the headset turned on and connected to the dongle?")
        if d[0] != 0:
            raise SystemExit("This headset does not have the F23E setting. Nothing was changed.")
        return d[5:5 + struct.unpack_from("<H", d, 3)[0]]

    def write(self, value):
        d = self.request(WRITE_NV, struct.pack("<H", KEY) + value)
        if d is None or d[0] != 0:
            raise SystemExit(f"Write not confirmed (response: {d.hex() if d else 'none'}). Run 'status'.")
        time.sleep(0.3)
        if self.read() != value:
            raise SystemExit("The value read back does not match. Run 'restore'.")


def main():
    ap = argparse.ArgumentParser(description="JBL Quantum 910 voice prompt volume")
    ap.add_argument("action", type=parse_action, help="status, low (39%%), mute (0%%), restore (100%%) or 0-100")
    ap.add_argument("--dry-run", action="store_true", help="show what would be written without writing it")
    a = ap.parse_args()
    with Headset() as headset:
        current = headset.read()
        volume = from_table(current)
        print("Current:", "unknown" if volume is None else f"{volume}%", current.hex())
        if a.action == "status":
            return
        percent = PRESETS.get(a.action, a.action)
        new = to_table(percent)
        if volume is None:
            raise SystemExit("Unexpected value (different firmware?). Nothing was written, to be safe.")
        if current == new:
            print("Already set, nothing to do.")
            return
        if a.dry_run:
            print(f"Dry run, would write: {percent}%", new.hex())
            return
        headset.write(new)
        print(f"Done: {percent}%")


if __name__ == "__main__":
    sys.exit(main())
