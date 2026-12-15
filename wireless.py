"""Private project Wi-Fi provisioning. Windows DPAPI protects local credentials."""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import time
from xml.sax.saxutils import escape

import serial

ROOT = Path(__file__).resolve().parent
if ROOT.parent.name == "outputs" and (ROOT.parent.parent/"work").is_dir():
    PRIVATE = ROOT.parent.parent/"work/StreetTwin-private"
else:
    PRIVATE = ROOT/".runtime/private"
PROFILE = PRIVATE/"network.dpapi"


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def protect(raw, decrypt=False):
    buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
    source, target = Blob(len(raw), buf), Blob()
    fn = (ctypes.windll.crypt32.CryptUnprotectData if decrypt
          else ctypes.windll.crypt32.CryptProtectData)
    if not fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        ctypes.windll.kernel32.LocalFree(target.data)


def config():
    return json.loads(protect(PROFILE.read_bytes(), decrypt=True))


def new_config():
    return dict(ssid="StreetTwin-25-"+secrets.token_hex(2).upper(), wifi=secrets.token_urlsafe(15),
                user="street25", password=secrets.token_urlsafe(18), address="192.168.4.1")


def join_windows_ap(cfg):
    ssid = escape(cfg["ssid"])
    xml = f"""<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
 <name>{ssid}</name><SSIDConfig><SSID><name>{ssid}</name></SSID></SSIDConfig>
 <connectionType>ESS</connectionType><connectionMode>manual</connectionMode>
 <MSM><security><authEncryption><authentication>WPA2PSK</authentication>
 <encryption>AES</encryption><useOneX>false</useOneX></authEncryption>
 <sharedKey><keyType>passPhrase</keyType><protected>false</protected>
 <keyMaterial>{escape(cfg['wifi'])}</keyMaterial></sharedKey></security></MSM>
</WLANProfile>"""
    PRIVATE.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=PRIVATE,suffix=".xml",delete=False) as f:
        f.write(xml.encode("utf-8"))
        temp = f.name
    try:
        subprocess.run(["netsh","wlan","add","profile",f"filename={temp}","user=current"],check=True)
    finally:
        os.unlink(temp)
    subprocess.run(["netsh","wlan","connect",f"name={cfg['ssid']}"],check=True)


def reconnect():
    if not PROFILE.exists():
        return False
    cfg = config()
    for attempt in range(9):
        try:
            with socket.create_connection((cfg["address"], 1883), timeout=.5):
                return True
        except OSError:
            if attempt == 0:
                # Only reconnect the configured board if its SSID is visible.
                scan = subprocess.run(["netsh", "wlan", "show", "networks"], capture_output=True)
                if cfg["ssid"].encode() not in scan.stdout:
                    return False
                subprocess.run(["netsh", "wlan", "connect", "name=" + cfg["ssid"]], capture_output=True)
            time.sleep(.45)
    return False


def provision(port):
    cfg = config() if PROFILE.exists() else new_config()
    frame = "HOSTAP "+" ".join(cfg[k].encode().hex() for k in ("ssid","wifi","user","password"))
    with serial.Serial(port,115200,timeout=.6,write_timeout=1) as dev:
        time.sleep(2)
        dev.reset_input_buffer()
        dev.write((frame+"\n").encode("ascii"))
        end=time.monotonic()+7
        while time.monotonic()<end:
            try:
                msg=json.loads(dev.read_until(size=1024))
            except (ValueError,UnicodeError):
                continue
            if msg.get("type")=="ack" and msg.get("cmd")=="HOSTAP":
                if not msg.get("ok"):
                    raise RuntimeError("ESP32 rejected the project Wi-Fi profile.")
                break
        else:
            raise RuntimeError("No HOSTAP acknowledgement. Check port and firmware revision.")
    PRIVATE.mkdir(parents=True, exist_ok=True)
    PROFILE.write_bytes(protect(json.dumps(cfg).encode()))
    time.sleep(2)
    join_windows_ap(cfg)
    print("Project network:",cfg["ssid"],"| MQTT:",cfg["address"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",help="ESP32 serial port; auto-detect if omitted")
    parser.add_argument("--join",action="store_true",help="Reconnect the PC to the configured project AP")
    parser.add_argument("--reconnect", action="store_true", help="Try the paired ESP32 before USB fallback")
    args=parser.parse_args()
    if args.reconnect:
        raise SystemExit(0 if reconnect() else 1)
    if args.join:
        join_windows_ap(config())
    else:
        if not args.port:
            from serial.tools import list_ports
            candidates = [p.device for p in list_ports.comports() if p.vid in {0x1A86, 0x10C4, 0x0403}]
            if len(candidates) != 1:
                parser.error("Select the ESP32 explicitly with --port COMx.")
            args.port = candidates[0]
        provision(args.port)
