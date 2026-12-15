# StreetTwin · Smart Street Lighting Digital Twin

StreetTwin models three street lamps controlled by an ESP32. The board sends sensor readings and lamp brightness over MQTT. A Three.js dashboard, also available through Node-RED, shows day or night based on the light sensor, displays motion detected by the shared PIR sensor, and lights each lamp according to its reported PWM duty cycle.

In automatic mode, the lamps turn off during the day. At night, they run at 25% brightness when the street is idle and rise to 100% when the PIR detects motion. They stay at full brightness for five seconds after the last detection. The dashboard estimates energy savings from the reported duty cycles and operating time.

## Dashboard previews

The offline simulator runs the 3D street without an ESP32. Here the street is quiet at night, so all three lamps run at **25%**.

![StreetTwin in automatic mode at night, with no motion and all three lamps at 25% brightness.](docs/images/dashboard-simulation-preview.png)

### How the lights respond

| Daylight · 0% | Night with motion · 100% |
| :---: | :---: |
| ![Daylight with all three street lamps off.](docs/images/dashboard-day-preview.png) | ![The same street at night with motion detected and all three lamps at full brightness.](docs/images/dashboard-night-preview.png) |

### Simulating a lamp failure

Lamp 2 still receives a **25%** brightness command, but its simulated current drops from **1.36 mA to 0 mA**. The other two lamps continue operating normally.

![Lamp 2 shows a simulated fault while lamps 1 and 3 show normal current.](docs/images/lamp-fault.png)

The dashed blue line shows Lamp 2's current falling to zero. The dashboard records the event in **Fault history**. Choose **Restore lamp** in the virtual board controls to clear the fault.

<p align="center">
  <img src="docs/images/virtual-current-chart.png" width="55%" alt="Lamp duty and virtual current charts, session energy estimates and the fault event for Lamp 2.">
  <img src="docs/images/virtual-board-controls.png" width="43%" alt="Virtual board controls with Night selected, a simulated failure on Lamp 2 and the Restore lamp button.">
</p>

## Run on Windows

1. Connect the light-dependent resistor (LDR) and a 220 Ω resistor as a voltage divider, with the junction wired to GPIO34. Connect the PIR output to GPIO27 and lamps 1, 2, and 3 to GPIO23, GPIO19, and GPIO18 respectively. See the [firmware wiring guide](firmware/README.md) for the full circuit.
2. Connect the ESP32 over USB. From the `firmware` directory, run `pio run -t upload` with PlatformIO to build and upload the firmware.
3. Install Python 3.13 with the Windows `py` launcher. With the board still connected over USB, run `Setup-WiFi.cmd` from the project root to set up the private Wi-Fi network and MQTT credentials.
4. Run `Start-StreetTwin.cmd` to open the [local dashboard](http://127.0.0.1:8765/). To access it through Node-RED, install Node.js and npm, then run `Start-NodeRED.cmd` and open the [Node-RED dashboard](http://127.0.0.1:1880/streettwin).
5. In **Calibrate the light sensor**, capture a dark reading with the LDR covered and a bright reading with the LDR illuminated. Review the suggested thresholds and select **Apply thresholds** to save them to the board.

The dashboard is prebuilt and runs locally. Choose **Day preview** or **Night preview** to explore the street with the board disconnected. Choose **Live** to follow the board's readings. See the [dashboard guide](ui/README.md) for controls and rebuild instructions.

## Virtual current / fault detection extension

The original firmware, wiring, network and 3D scene are unchanged. Each lamp now has a **virtual current sensor**. The expected average current is calculated from the nominal 3.3 V / 220 Ω LED model and reported PWM; the injected open circuit sets the simulated current to zero. A fault is detected on fresh telemetry if PWM > 0 and virtual current is below 20% of expected. An off lamp does not generate a false fault. Removing the injection (or switching a lamp off) clears the active alarm on the next sample. This is an educational fault model, **not physical current measurement or real lamp failure detection**. The scene and original energy estimate still represent reported PWM, not the hypothetical open circuit.

- Existing hardware mode: run the original `Start-StreetTwin.cmd` and `Start-NodeRED.cmd` as before. No firmware changes or new dependencies.
- Offline test: close any live StreetTwin window and double-click `Start-Simulation.cmd` (requires Python 3 with the Windows `py` launcher). Open http://127.0.0.1:8765/ in your browser. This mode uses an explicitly labeled virtual ESP32 and does not connect to MQTT or physical hardware. It uses only Python's standard library. Choose Night, Day, or Motion using the virtual controls. Manual brightness also works on the virtual board.
- Test a fault: choose **Night**, select a lamp under **Test lamp failure** and click **Simulate failure**. The simulated current should fall to zero; the expected current remains positive, a warning appears, and a detection event is recorded. Click **Restore lamp** to restore normal operation. Try injecting a fault during Day: there should be no active warning until the lamp is commanded on.
- The original CSV download now contains clearly labeled simulated current fields; the `data` folder also contains a separate `-faults.csv` file per session. Offline test logs are stored separately in `data/simulation`.
