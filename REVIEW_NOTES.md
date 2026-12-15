# StreetTwin review

## Changes
- New streetlamp logo in the existing header, retaining the same three navigation anchors.
- PWM and virtual-current charts now have numeric axes, seconds relative to the latest sample, consistent color/dash legends and gaps for missing telemetry.
- Live launcher refuses to reuse an active simulation session. Wi-Fi provisioning auto-detects a single supported USB serial adapter instead of assuming COM5.
- Firmware files, pin mappings, Three.js scene source and embedded renderer are byte-identical to the original uploaded GitHub archive.

## Tests performed (offline)
- Native C++ controller test: daylight, night idle, motion hold, manual PWM, AUTO, invalid command and threshold rejection.
- Python simulation HTTP API: day/night, five-second motion, per-lamp PWM, threshold changes, 75% theoretical savings at 25% uniform PWM, virtual open circuit, commanded-off lamp, re-detection and clearing, telemetry and fault CSV, chart timestamps.
- Chromium UI via a test bridge to the running HTTP API: day/night buttons, fault injection and clearing, status and chart rendering; three navigation links retained.
- Python syntax and Node-RED JSON parsed; HTTP route paths match the Python gateway.
- The README screenshots show the WebGL scene in Chrome with simulated sensor readings, including daylight, nighttime motion and a virtual open circuit on Lamp 2.

## Not tested on physical hardware
- ESP32 firmware flash/build for the target board, USB/Wi-Fi/MQTT live connection, physical LEDs, LDR/PIR calibration, and actual Node-RED runtime on Windows still require a real-device test.
- Confirm GPIO34 (LDR), GPIO27 (PIR), GPIO23/19/18 (LEDs 1–3), shared ground and actual resistor values against the original firmware wiring guide. The power/current model assumes 220-ohm LED series resistors and nominal forward voltages; values are estimates, not measured current. Fault injection is virtual and never switches off the physical LEDs. A CLEARED event when commanded off means the alarm is no longer detectable, not proof of physical repair.

Run Start-Simulation.cmd to test without hardware. Close it before Start-StreetTwin.cmd for a real ESP32 session. Start-NodeRED.cmd can be opened after the Python service starts. For an actual demo set Scene lighting to Live; Day/Night preview changes the 3D display only, while Virtual environment controls the simulated board.
