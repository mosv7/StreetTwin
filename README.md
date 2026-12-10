# StreetTwin · Smart Street Lighting Digital Twin

StreetTwin models three street lamps controlled by an ESP32. The board sends sensor readings and lamp brightness over MQTT. A Three.js dashboard, also available through Node-RED, shows day or night based on the light sensor, displays motion detected by the shared PIR sensor, and lights each lamp according to its reported PWM duty cycle.

In automatic mode, the lamps turn off during the day. At night, they run at 25% brightness when the street is idle and rise to 100% when the PIR detects motion. They stay at full brightness for five seconds after the last detection. The dashboard estimates energy savings from the reported duty cycles and operating time.

## Dashboard previews

### Daytime

![StreetTwin dashboard in Day preview, showing the residential street with all three lamps off.](docs/images/dashboard-day-preview.png)

### Nighttime

![StreetTwin dashboard in Night preview, showing the three lamps casting pools of light on the road.](docs/images/dashboard-night-preview.png)

## Run on Windows

1. Connect the light-dependent resistor (LDR) and a 220 Ω resistor as a voltage divider, with the junction wired to GPIO34. Connect the PIR output to GPIO27 and lamps 1, 2, and 3 to GPIO23, GPIO19, and GPIO18 respectively. See the [firmware wiring guide](firmware/README.md) for the full circuit.
2. Connect the ESP32 over USB. From the `firmware` directory, run `pio run -t upload` with PlatformIO to build and upload the firmware.
3. Install Python 3.13 with the Windows `py` launcher. With the board still connected over USB, run `Setup-WiFi.cmd` from the project root to set up the private Wi-Fi network and MQTT credentials.
4. Run `Start-StreetTwin.cmd` to open the [local dashboard](http://127.0.0.1:8765/). To access it through Node-RED, install Node.js and npm, then run `Start-NodeRED.cmd` and open the [Node-RED dashboard](http://127.0.0.1:1880/streettwin).
5. In **Calibrate the light sensor**, capture a dark reading with the LDR covered and a bright reading with the LDR illuminated. Review the suggested thresholds and select **Apply thresholds** to save them to the board.

The dashboard is prebuilt and runs locally. Choose **Day preview** or **Night preview** to explore the street with the board disconnected. Choose **Live** to follow the board's readings. See the [dashboard guide](ui/README.md) for controls and rebuild instructions.
