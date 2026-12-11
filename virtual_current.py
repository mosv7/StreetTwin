"""Virtual current monitoring; no reading in this module is measured current."""
from collections import deque
from datetime import datetime, timezone

FULL_CURRENT_MA = tuple(1000 * (3.3 - vf) / 220 for vf in (2.0, 2.1, 2.2))
FAULT_RATIO = 0.2


class VirtualCurrentMonitor:
    """Inject an open circuit into the virtual sensor, then detect it by residual."""
    def __init__(self):
        self.injected = 0
        self.readings = []
        self.active = set()
        self.events = deque(maxlen=100)

    def sample(self, duties, timestamp=None):
        timestamp = timestamp or datetime.now(timezone.utc).isoformat(timespec='milliseconds')
        readings = []
        for index, (duty, nominal) in enumerate(zip(duties, FULL_CURRENT_MA), 1):
            expected = nominal * duty / 100
            simulated = 0.0 if self.injected == index else expected
            # A commanded-off lamp cannot be diagnosed as open circuit.
            status = ('OFF' if duty == 0 else 'FAULT' if simulated < expected * FAULT_RATIO else 'NORMAL')
            readings.append(dict(lamp=index, expected_ma=round(expected, 3),
                                 simulated_ma=round(simulated, 3), status=status,
                                 injected=self.injected == index))
        detected = {r['lamp'] for r in readings if r['status'] == 'FAULT'}
        events = []
        for lamp in sorted(self.active | detected):
            if (lamp in self.active) == (lamp in detected):
                continue
            row = readings[lamp-1]
            event = dict(utc=timestamp, lamp=lamp, event='DETECTED' if lamp in detected else 'CLEARED',
                         expected_ma=row['expected_ma'], simulated_ma=row['simulated_ma'],
                         source='SIMULATED')
            self.events.append(event)
            events.append(event)
        self.active = detected
        self.readings = readings
        return events

    def alarm(self):
        if not self.active:
            return None
        lamp = min(self.active)
        return dict(simulated=True, lamp=lamp, message=f'Virtual current below 20% of expected at lamp {lamp}')
