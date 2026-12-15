"""MQTT/USB gateway and energy model for the three-lamp teaching rig."""
import argparse
import asyncio
import csv
import json
import logging
import re
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from virtual_current import VirtualCurrentMonitor

# Hardware dependencies are loaded only in live mode.

ROOT = Path(__file__).resolve().parent
TOPIC = "course/team1/street25"
WATTS = [3.3 * (3.3 - vf) / 220 for vf in (2.0, 2.1, 2.2)]
FIELDS = ["utc", "seq", "ms", "ldr", "motion", "night", "mode", "duty1",
          "duty2", "duty3", "interval_s", "energy_wh", "baseline_wh", "saved_pct",
          "raw_adc", "low", "high", "transport", "current_source", "injected_lamp",
          "target1", "target2", "target3",
          *[f"lamp{i}_{field}" for i in range(1, 4) for field in ("expected_ma", "simulated_ma", "status")]]


def checked_command(cmd):
    if not isinstance(cmd, str):
        return False
    if cmd == "AUTO" or re.fullmatch(r"FAULT [0-3]", cmd):
        return True
    if re.fullmatch(r"SET [123] [0-9]{1,3}", cmd):
        return int(cmd.split()[-1]) <= 100
    if re.fullmatch(r"THRESH [0-9]{1,4} [0-9]{1,4}", cmd):
        low, high = map(int, cmd.split()[1:])
        return 0 <= low < high <= 4095
    return False


def valid_sample(s):
    def uint(value, high):
        return type(value) is int and 0 <= value <= high
    if "fault" in s or "target" in s:
        fault, target = s.get("fault"), s.get("target")
        if not uint(fault, 3) or not isinstance(target, list) or len(target) != 3:
            return False
        if not all(uint(d, 100) for d in target):
            return False
        if s.get("duty") != [0 if i == fault else d for i, d in enumerate(target, 1)]:
            return False
    return (s.get("type") == "telemetry" and uint(s.get("ldr"), 4095)
            and all(uint(s.get(k), 0xffffffff) for k in ("seq", "ms"))
            and all(s.get(k) in (0, 1) for k in ("motion", "night"))
            and isinstance(s.get("mode"), str) and isinstance(s.get("duty"), list)
            and len(s["duty"]) == 3 and all(uint(v, 100) for v in s["duty"]))


class StreetTwin:
    def __init__(self, port, directory, client, radio=None):
        self.port = port
        self.client = client
        self.radio = radio
        self.lock = threading.RLock()
        self.command_lock = threading.RLock()
        self.updated = threading.Condition(self.lock)
        self.ack = threading.Event()
        self.stop = threading.Event()
        self.pending = self.reply = self.device = None
        self.pending_id = None
        self.sample = self.previous = self.last_seen = self.alarm = None
        self.last_tick = 0.0
        self.virtual = VirtualCurrentMonitor()
        self.history = deque(maxlen=120)
        self.per_lamp = [0.0] * 3
        self.baseline = 0.0
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / datetime.now().strftime("street-%Y%m%d-%H%M%S-%f.csv")
        self.file = self.path.open("x", newline="", encoding="utf-8")
        self.writer = csv.writer(self.file)
        self.writer.writerow(FIELDS)
        self.file.flush()
        self.fault_path = self.path.with_name(self.path.stem + "-faults.csv")
        with self.fault_path.open("x", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(["utc", "lamp", "event", "expected_ma", "simulated_ma", "source"])

    def transport(self):
        return "Wi-Fi / MQTT" if self.radio else "USB serial"

    def publish(self, suffix, payload):
        self.client.publish(TOPIC + "/" + suffix, json.dumps(payload, allow_nan=False))

    def energy(self):
        wh = sum(self.per_lamp)
        savings = 100 * (1-wh/self.baseline) if self.baseline else 0.0
        return dict(wh=wh, baseline_wh=self.baseline, per_lamp_wh=self.per_lamp[:],
                    saved_pct=min(100.0, max(0.0, savings)))

    def live(self):
        available = self.radio.is_connected() if self.radio else self.device is not None
        return available and time.monotonic() - self.last_tick < 3

    def state(self):
        with self.lock:
            return dict(connected=self.live(), port=self.port, sample=self.sample,
                        transport=self.transport(),
                        simulation=False, last_seen=self.last_seen, energy=self.energy(),
                        history=list(self.history), alarm=self.alarm if self.live() else None,
                        virtual_current=self.virtual.readings if self.live() else [],
                        injected_lamp=self.virtual.injected, fault_history=list(self.virtual.events))

    def store(self, s):
        with self.lock:
            prev = self.previous
            dt = 0.0
            if prev and s["seq"] == (prev["seq"]+1) % (2**32):
                delta = (s["ms"]-prev["ms"]) % (2**32)
                if 0 < delta <= 2000:
                    dt = delta/1000
                    for i, power in enumerate(WATTS):
                        self.per_lamp[i] += power * prev["duty"][i]/100 * dt/3600
                    self.baseline += sum(WATTS)*dt/3600
            self.last_tick = time.monotonic()
            self.last_seen = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
            self.previous = self.sample = s
            self.virtual.injected = s.get("fault", 0)
            targets = s.get("target", s["duty"])
            events = self.virtual.sample(targets, self.last_seen)
            self.updated.notify_all()
            self.alarm = self.virtual.alarm()
            readings = self.virtual.readings
            self.history.append(dict(t=self.last_tick, ldr=s["ldr"], duty=s["duty"],
                                     current_ma=[r["simulated_ma"] for r in readings]))
            if events:
                with self.fault_path.open("a", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    for event in events:
                        writer.writerow([event[k] for k in ("utc", "lamp", "event", "expected_ma", "simulated_ma", "source")])
                        self.publish("alarm", {**event, "simulated": True, "active": event["event"] == "DETECTED"})
            e = self.energy()
            self.writer.writerow([self.last_seen, s["seq"], s["ms"], s["ldr"],
                                  int(s["motion"]), int(s["night"]), s["mode"], *s["duty"],
                                  dt, e["wh"], e["baseline_wh"], e["saved_pct"],
                                  s.get("raw"),s.get("low"),s.get("high"),
                                  self.transport(), "SIMULATED", self.virtual.injected, *targets,
                                  *[r[field] for r in readings for field in ("expected_ma", "simulated_ma", "status")]])
            self.file.flush()
        self.publish("telemetry", s)
        self.publish("twin/predict", dict(**e, full_on_w=WATTS,
                     next_hour_wh_if_unchanged=sum(w*d/100 for w,d in zip(WATTS,s["duty"])),
                     virtual_current=readings, current_source="SIMULATED"))

    def receive(self):
        while not self.stop.is_set():
            try:
                with serial.Serial(self.port, 115200, timeout=.4, write_timeout=.5) as device:
                    with self.lock:
                        self.device = device
                    while not self.stop.is_set():
                        raw = device.read_until(size=768)
                        try:
                            msg = json.loads(raw)
                        except (ValueError, UnicodeError):
                            continue
                        if not isinstance(msg, dict):
                            continue
                        if valid_sample(msg):
                            self.store(msg)
                        elif msg.get("type") == "ack":
                            self.accept_ack(msg)
            except (serial.SerialException, OSError) as err:
                logging.warning("USB %s: %s", self.port, err)
            finally:
                with self.lock:
                    self.device = self.previous = None
                    self.last_tick = 0
                    self.ack.set()
            self.stop.wait(2)

    def accept_ack(self, msg):
        with self.lock:
            if self.pending == msg.get("cmd") and (not self.radio or msg.get("id")==self.pending_id):
                self.reply = msg.get("ok") is True
                self.ack.set()
        self.publish("state", msg)

    def radio_message(self, client, userdata, packet):
        if packet.retain or len(packet.payload)>2048:
            return
        try:
            msg = json.loads(packet.payload)
        except (ValueError, UnicodeError):
            return
        if not isinstance(msg, dict):
            return
        if packet.topic == TOPIC+"/telemetry" and valid_sample(msg):
            self.store(msg)
        elif packet.topic == TOPIC+"/state" and msg.get("type")=="ack":
            self.accept_ack(msg)

    def command(self, cmd):
        if not checked_command(cmd):
            return dict(ok=False, error="Invalid command")
        with self.command_lock:
            with self.lock:
                if not self.live():
                    return dict(ok=False, error="No fresh ESP32 telemetry")
                self.pending, self.reply = cmd, None
                self.pending_id = secrets.token_hex(6) if self.radio else None
                self.ack.clear()
                try:
                    if self.radio:
                        sent = self.radio.publish(TOPIC+"/cmd", json.dumps({"cmd":cmd,"id":self.pending_id}))
                        if sent.rc != mqtt.MQTT_ERR_SUCCESS:
                            self.pending = None
                            return dict(ok=False, error="Wi-Fi publish failed")
                    else:
                        self.device.write((cmd+"\n").encode("ascii"))
                except (serial.SerialException, OSError):
                    self.pending = None
                    return dict(ok=False, error="USB write failed")
            self.ack.wait(2)
            with self.lock:
                self.pending = None
                if self.reply is True:
                    return dict(ok=True, cmd=cmd)
                return dict(ok=False, error="ESP32 rejected command" if self.reply is False
                            else "ESP32 acknowledgement missing")

    def fault(self, lamp):
        with self.command_lock:
            with self.lock:
                if not self.live() or not self.sample:
                    return dict(ok=False, error="Waiting for the board to reconnect.")
                if "fault" not in self.sample:
                    return dict(ok=False, error="Update the ESP32 firmware to enable lamp tests.")
                previous = self.sample
            result = self.command(f"FAULT {lamp}")
            if not result["ok"]:
                return result
            with self.updated:
                confirmed = self.updated.wait_for(
                    lambda: self.sample is not previous and self.sample.get("fault") == lamp, timeout=2)
                if not confirmed:
                    return dict(ok=False, error="Output unconfirmed. Check the latest board readings.")
                return dict(ok=True, lamp=lamp, duty=self.sample["duty"])


class Web(BaseHTTPRequestHandler):
    def send(self, status, body, mime, **headers):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in headers.items():
            self.send_header(key.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def result(self, value, code=200):
        self.send(code, json.dumps(value, allow_nan=False).encode(), "application/json")

    def do_GET(self):
        twin = self.server.twin
        path = urlsplit(self.path).path
        if path == "/api/state":
            self.result(twin.state())
        elif path == "/api/csv":
            with twin.lock:
                data = twin.path.read_bytes()
            self.send(200, data, "text/csv", Content_Disposition='attachment; filename="street-session.csv"')
        elif path == "/" and (ROOT/"ui/index.html").is_file():
            self.send(200, (ROOT/"ui/index.html").read_bytes(), "text/html; charset=utf-8")
        else:
            self.result({"error": "Unknown route"}, 404)

    def do_POST(self):
        if self.headers.get_content_type() != "application/json":
            return self.result({"ok": False, "error": "JSON required"}, 415)
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).hostname not in {"localhost", "127.0.0.1"}:
            return self.result({"ok": False, "error": "Local requests only"}, 403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 512:
                raise ValueError()
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError()
        except (ValueError, UnicodeError):
            return self.result({"ok": False, "error": "Invalid request body"}, 400)
        twin = self.server.twin
        if self.path == "/api/command":
            value = twin.command(body.get("cmd"))
            self.result(value, 200 if value["ok"] else 409)
        elif self.path == "/api/fault" and type(body.get("lamp")) is int and 0 <= body["lamp"] <= 3:
            value = twin.fault(body["lamp"])
            self.result(value, 200 if value["ok"] else 409)
        else:
            self.result({"ok": False, "error": "Invalid route or lamp"}, 400)

    def log_message(self, fmt, *args):
        if self.command != "GET":
            logging.info(fmt, *args)


async def run(args):
    global mqtt, serial
    import paho.mqtt.client as mqtt
    import serial
    from amqtt.broker import Broker
    from serial.tools import list_ports
    from wireless import PROFILE, config as wireless_config
    net = wireless_config() if PROFILE.exists() and not args.usb else None
    if not net and not args.port:
        candidates = [p.device for p in list_ports.comports() if p.vid in {0x1A86,0x10C4,0x0403}]
        if len(candidates) != 1:
            raise SystemExit("Select the ESP32 explicitly with --port COMx.")
        args.port = candidates[0]
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{args.mqtt}"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}}})
    await broker.start()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="street25-usb")
    radio = None
    if net:
        radio = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id="street25-twin")
        radio.username_pw_set(net["user"],net["password"])
        def radio_connected(c, userdata, flags, reason, props):
            if not reason.is_failure:
                c.subscribe([(TOPIC+"/telemetry",0),(TOPIC+"/state",0)])
        radio.on_connect = radio_connected
    twin = StreetTwin(net["address"]+":1883" if net else args.port, args.data, client,radio)
    def connected(c, userdata, flags, reason, props):
        c.subscribe(TOPIC+"/cmd")
    def incoming(c, userdata, msg):
        if msg.retain or len(msg.payload) > 512:
            return
        try:
            data = json.loads(msg.payload)
        except (ValueError, UnicodeError):
            return
        cmd = data.get("cmd") if isinstance(data, dict) else None
        result = twin.command(cmd)
        if not result["ok"]:
            twin.publish("state", {**result, "cmd": cmd})
    client.on_connect, client.on_message = connected, incoming
    server = ThreadingHTTPServer(("127.0.0.1", args.http), Web)
    server.twin = twin
    reader = None
    client.connect_async("127.0.0.1", args.mqtt)
    client.loop_start()
    if radio:
        radio.on_message = twin.radio_message
        radio.connect_async(net["address"],1883,keepalive=10)
        radio.loop_start()
    else:
        reader = threading.Thread(target=twin.receive, daemon=True)
        reader.start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Dashboard http://127.0.0.1:{args.http}/  |  {twin.port}  |  {twin.path}", flush=True)
    try:
        await asyncio.Event().wait()
    finally:
        twin.stop.set()
        await asyncio.to_thread(server.shutdown)
        server.server_close()
        if reader:
            reader.join(3)
        if radio:
            radio.disconnect()
            radio.loop_stop()
        client.disconnect()
        client.loop_stop()
        twin.file.close()
        await broker.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", help="USB serial port (auto-detect when omitted)")
    parser.add_argument("--usb", action="store_true",help="Use USB serial even if a Wi-Fi profile exists")
    parser.add_argument("--http", type=int, default=8765)
    parser.add_argument("--mqtt", type=int, default=1883)
    parser.add_argument("--data", type=Path, default=ROOT/"data")
    parser.add_argument("--simulate", action="store_true", help="Offline virtual board, no hardware or MQTT")
    logging.basicConfig(level=logging.WARNING)
    args = parser.parse_args()
    if args.simulate:
        from simulation import run_simulation
        run_simulation(args, StreetTwin, Web)
    else:
        asyncio.run(run(args))
