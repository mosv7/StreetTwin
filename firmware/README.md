# StreetTwin ESP32 firmware

Target board is a classic ESP32 Dev Module with 4 MB SPI flash. The ESP32 controls the lamps locally and serves an authenticated MQTT broker over Wi-Fi. USB serial at 115200 baud, 8N1 remains available for commands, telemetry, calibration, and provisioning.

## Wiring and control

| Signal | ESP32 pin | Connection |
| --- | --- | --- |
| Ambient light | GPIO34 | ADC1 input at the junction of an LDR to 3.3 V and a 220 Ω resistor to GND. Light increases the ADC reading. |
| Motion | GPIO27 | Active-high PIR output at 3.3 V logic. |
| Lamp 1 | GPIO23 | Active-high LED PWM through a series resistor. |
| Lamp 2 | GPIO19 | Active-high LED PWM through a series resistor. |
| Lamp 3 | GPIO18 | Active-high LED PWM through a series resistor. |

The board samples the light sensor in 12-bit ADC mode with 0 dB attenuation and reads the PIR every 40 ms. Initial calibration uses provisional counts of 35 for night and 100 for day. Between those thresholds the filter keeps the previous day/night state. At startup it uses the midpoint between the stored thresholds. Automatic lamps run at 0% in daylight, 25% at night when idle, and 100% at night with motion. The motion hold extends 5 seconds beyond the last active PIR sample.

Use `CAL` to read the unfiltered ADC count and current thresholds over USB. Compare covered and illuminated readings on the attached LDR and set thresholds within the measured span. `THRESH` persists calibration in flash. Manual lamp overrides and active fault tests reset on restart. The controller keeps calculating each target during a test. Only the selected PWM output is suppressed.

## Wi-Fi and broker

Provision through USB using one of these commands. Encode each credential separately as hexadecimal UTF-8 bytes and terminate the line with LF or CRLF.

```text
HOSTAP <ssid-hex> <wpa2-password-hex> <mqtt-user-hex> <mqtt-password-hex>
HOSTNET <ssid-hex> <wifi-password-hex-or-> <mqtt-user-hex> <mqtt-password-hex>
```

`HOSTAP` starts a private 2.4 GHz WPA2 access point. Its passphrase must be 8–63 bytes. Connect the presentation computer to that network and point the MQTT client at the board IP shown in USB status (normally `192.168.4.1`), port `1883`. `HOSTNET` joins a 2.4 GHz network as a station and exposes the same broker on its assigned IP. `-` can represent an empty Wi-Fi password in station mode. Both modes require a nonempty MQTT username and password. Keep the MQTT link on the private Wi-Fi network since port 1883 uses plain MQTT. The board stores provisioned values in nonvolatile storage. USB acknowledgement echoes only `HOSTAP` or `HOSTNET`, without any credential tokens.

USB status is sent every 2 seconds and on `CAL`, with `host` set to `ap`, `sta`, or `off`. `mqtt` indicates that the broker is listening. `rssi` is populated in station mode.

```json
{"type":"status","host":"ap","wifi":true,"mqtt":true,"ip":"192.168.4.1","rssi":0,"raw":24,"low":35,"high":100}
```

## Telemetry and commands

The board generates the same telemetry on USB and MQTT about every 500 ms. It reports uptime in milliseconds, filtered and raw ADC counts, live PIR state, day/night state, and three lamp duty percentages.

```json
{"type":"telemetry","seq":1,"ms":500,"ldr":24,"raw":24,"low":35,"high":100,"motion":false,"night":true,"mode":"auto","duty":[25,0,25],"target":[25,25,25],"fault":2}
```

| MQTT topic | Direction |
| --- | --- |
| `course/team1/street25/telemetry` | Board publishes telemetry. |
| `course/team1/street25/cmd` | Controller publishes a JSON command. |
| `course/team1/street25/state` | Board publishes a command acknowledgement. |

USB commands are plain text. MQTT accepts the same control string in a JSON `cmd` field. It also accepts structured `SET` and `THRESH` commands.

| USB control | MQTT example | Effect |
| --- | --- | --- |
| `SET 2 60` | `{"cmd":"SET","lamp":2,"percent":60,"id":"example-1"}` | Override lamp 2 to 60%. Lamp index 1–3 and duty 0–100. Other lamps keep their current overrides or continue in automatic mode. |
| `AUTO` | `{"cmd":"AUTO"}` | Clear all overrides. |
| `THRESH 35 100` | `{"cmd":"THRESH","low":35,"high":100}` | Store night and day thresholds with 0 ≤ low < high ≤ 4095. |
| `FAULT 2` | `{"cmd":"FAULT 2"}` | Disable channel 2 for a failure test. Use 1, 2 or 3 to select a channel. |
| `FAULT 0` | `{"cmd":"FAULT 0"}` | Release the test and apply the latest targets. |
| `CAL` | | Request immediate USB status. |

Acknowledgements carry the control command and a Boolean `ok`. For example, the MQTT acknowledgement for `example-1` is `{"type":"ack","cmd":"SET 2 60","ok":true,"id":"example-1"}`. Telemetry reports `mode:"manual"` while any override is active. USB can be disconnected after provisioning if the ESP32 continues receiving power.

## Build and flash

From this directory, run `pio run` to build or `pio run -t upload --upload-port COM5` to build and upload. Substitute the port assigned to your board, and close software using the serial port before uploading.
