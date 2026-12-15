# StreetTwin · Smart Street Lighting Digital Twin

StreetTwin connects three ESP32-controlled LEDs to a Three.js street scene. Each street lamp mirrors the PWM output of one LED. The dashboard receives light, motion and brightness readings over Wi-Fi/MQTT or USB and runs locally, either directly or through Node-RED.

In automatic mode, the lamps turn off in daylight and dim to **25%** on a quiet night. Motion raises all three to **100%** until five seconds after the last active PIR reading.

## Start on Windows

Install Python 3.13 with the Windows `py` launcher. To explore the dashboard without hardware, double-click **Start-Simulation.cmd**. The repository includes the built dashboard, so the simulator needs no npm install.

| Action | Double-click |
| --- | --- |
| Connect to a [configured ESP32](#esp32-setup) and open the dashboard | [Start-StreetTwin.cmd](Start-StreetTwin.cmd) |
| Try day, night, motion and faults on a virtual board | [Start-Simulation.cmd](Start-Simulation.cmd) |
| Stop the local dashboard services | [Stop-StreetTwin.cmd](Stop-StreetTwin.cmd) |

Run either start script to switch modes. The ESP32 keeps controlling its LEDs while it has power, even after the local dashboard stops.

## Dashboard previews

The offline simulator runs the 3D street without an ESP32. Here the street is quiet at night, so all three lamps run at **25%**.

![StreetTwin in automatic mode at night, with no motion and all three lamps at 25% brightness.](docs/images/dashboard-simulation-preview.png)

### How the lights respond

| Daylight · 0% | Night with motion · 100% |
| :---: | :---: |
| ![Daylight with all three street lamps off.](docs/images/dashboard-day-preview.png) | ![The same street at night with motion detected and all three lamps at full brightness.](docs/images/dashboard-night-preview.png) |

## Test a lamp failure

**Hardware mode turns off the selected physical LED.** Check for **Live telemetry** before testing the ESP32. In **Offline simulation**, only the virtual lamp changes. If you are upgrading from earlier firmware, [flash the current version](#esp32-setup) first so the board understands the `FAULT` command.

1. Keep **Scene lighting** on **Live**. Choose a lit lamp under **Board controls → Test lamp failure**. In the simulator, choose **Night** to light the street.
2. Select **Simulate failure**. The selected lamp goes dark, a red marker appears above it and **Fault history** records the event. The other lamps keep following their own settings.
3. Select **Restore lamp**. The lamp returns to its current automatic or manual target and the dashboard records the clearance.

In this simulator capture, Lamp 2 still has a **25% target** while its output is **0%**. Lamps 1 and 3 stay at 25%.

![Night scene with a red test marker above the dark middle lamp. The three output cards read 25%, 0% and 25%.](docs/images/lamp-fault.png)

The dashed blue lines show Lamp 2's PWM dropping to zero and its simulated current falling from **1.36 mA to 0 mA**.

<p align="center">
  <img src="docs/images/virtual-current-chart.png" width="55%" alt="Lamp duty and virtual current charts, session energy estimates and the fault event for Lamp 2.">
  <img src="docs/images/virtual-board-controls.png" width="43%" alt="Virtual board controls with Night selected, a simulated failure on Lamp 2 and the Restore lamp button.">
</p>

## ESP32 setup

1. Connect the light-dependent resistor (LDR) and a 220 Ω resistor as a voltage divider, with the junction wired to GPIO34. Connect the PIR output to GPIO27 and lamps 1, 2, and 3 to GPIO23, GPIO19, and GPIO18 respectively. See the [firmware wiring guide](firmware/README.md) for the full circuit.
2. Connect the ESP32 over USB. From the `firmware` directory, run `pio run -t upload` with PlatformIO to build and upload the firmware.
3. For wireless operation, keep the USB cable connected and run [Setup-WiFi.cmd](Setup-WiFi.cmd) once to configure the board's private Wi-Fi network and MQTT credentials. For USB only, skip pairing.
4. Run `Start-StreetTwin.cmd`. It tries the paired Wi-Fi network first and can fall back to USB. To select a specific USB port, run `Start-StreetTwin.cmd -Usb -Port COM5` in Command Prompt, replacing `COM5` with your port.
5. Open **Advanced: light sensor settings** and find **Calibrate the light sensor**. Capture a dark reading with the LDR covered and a bright reading with the LDR illuminated. Review the suggested thresholds and select **Apply thresholds** to save them to the board.

Install Node.js and npm before launching if you want the [Node-RED dashboard](http://127.0.0.1:1880/streettwin). The launcher opens the [direct dashboard](http://127.0.0.1:8765/) when Node-RED is unavailable. **Day preview** and **Night preview** change only the scene. See the [dashboard guide](ui/README.md) for controls and rebuild instructions.

## Reading the telemetry

The ESP32 reports three values that explain the Lamp 2 test above.

| Field | Example | Meaning |
| --- | --- | --- |
| `target` | `[25, 25, 25]` | Requested brightness of lamps 1, 2 and 3 in percent |
| `duty` | `[25, 0, 25]` | PWM actually applied to each output in percent |
| `fault` | `2` | Lamp selected for the test, or `0` when no test is active |

Only one lamp can be tested at a time. Refreshing the page preserves the test. Restoring the lamp or resetting the board clears it. A lamp with a zero target stays off without raising a new alarm.

**Current and energy are estimates.** The dashboard compares applied PWM with a full-brightness baseline over the same period to estimate energy savings. The current model uses the target, a 3.3 V supply, a 220 Ω resistor and each LED's forward voltage. It flags a simulated fault when current falls below 20% of a positive expected value. The prototype has no current sensor, so it cannot independently detect a disconnected or burned-out LED.

Session CSV files and separate `-faults.csv` event logs are saved in `data/` for hardware runs and `data/simulation/` for offline runs.
