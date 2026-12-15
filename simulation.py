"""Optional, clearly labeled virtual board for trying the existing dashboard offline."""
import threading
import time
from http.server import ThreadingHTTPServer


class NullClient:
    def publish(self, *args, **kwargs):
        pass


def run_simulation(args, base, web):
    class SimulatedTwin(base):
        def __init__(self):
            super().__init__('Virtual ESP32', args.data / 'simulation', NullClient())
            self.night = True
            self.motion_until = 0.0
            self.overrides = [None] * 3
            self.fault_lamp = 0
            self.low, self.high = 35, 100
            self.sequence = 0
            self.started = time.monotonic()

        def transport(self):
            return 'SIMULATION (no ESP32)'

        def live(self):
            return time.monotonic() - self.last_tick < 3 and self.sample is not None

        def state(self):
            value = super().state()
            value['simulation'] = True
            return value

        def command(self, cmd):
            from twin import checked_command
            with self.lock:
                if cmd == 'SIM DAY':
                    self.night = False
                elif cmd == 'SIM NIGHT':
                    self.night = True
                elif cmd == 'SIM MOTION':
                    self.motion_until = time.monotonic() + 5
                elif not checked_command(cmd):
                    return dict(ok=False, error='Invalid simulation command')
                elif cmd == 'AUTO':
                    self.overrides = [None] * 3
                elif cmd.startswith('FAULT '):
                    self.fault_lamp = int(cmd.split()[1])
                elif cmd.startswith('SET '):
                    _, lamp, duty = cmd.split()
                    self.overrides[int(lamp)-1] = int(duty)
                elif cmd.startswith('THRESH '):
                    _, low, high = cmd.split()
                    self.low, self.high = int(low), int(high)
                return dict(ok=True, cmd=cmd)

        def loop(self):
            while not self.stop.is_set():
                with self.lock:
                    now = time.monotonic()
                    motion = now < self.motion_until
                    auto = 0 if not self.night else (100 if motion else 25)
                    targets = [auto if d is None else d for d in self.overrides]
                    duties = targets.copy()
                    if self.fault_lamp:
                        duties[self.fault_lamp - 1] = 0
                    light = max(0, self.low-10) if self.night else min(4095, self.high+100)
                    self.sequence += 1
                    self.store(dict(type='telemetry', seq=self.sequence, ms=int((now-self.started)*1000),
                                    ldr=light, raw=light, low=self.low, high=self.high,
                                    motion=motion, night=self.night,
                                    mode='manual' if any(d is not None for d in self.overrides) else 'auto',
                                    duty=duties, target=targets, fault=self.fault_lamp))
                self.stop.wait(.5)

    twin = SimulatedTwin()
    server = ThreadingHTTPServer(('127.0.0.1', args.http), web)
    server.twin = twin
    thread = threading.Thread(target=twin.loop, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{args.http}/'
    print(f'SIMULATION ONLY (no ESP32 or MQTT) | {url} | {twin.path}', flush=True)
    # The Windows launcher opens the browser separately.
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        twin.stop.set()
        thread.join(2)
        server.server_close()
        twin.file.close()
