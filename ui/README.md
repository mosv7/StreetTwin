# StreetTwin dashboard

The Python bridge serves the self-contained dashboard at [http://127.0.0.1:8765/](http://127.0.0.1:8765/). It polls the bridge once per second. When the board disconnects, the dashboard labels the last received sample and disables board commands. Before the first sample, the readings are empty.

- **Neighborhood view** renders a Three.js residential street. In Live mode the LDR decision sets the sky, ambient light and lit windows. Each numbered pole follows its own reported PWM. A shared PIR indicator appears on live motion. Drag the view, use the orbit buttons or select Reset view. Day and Night previews change only the visualization, with example duties of 0% and 85% respectively. The scene loads locally on the ESP32 private network without a CDN. Browsers without WebGL display a street layout and retain access to telemetry.
- **Board controls** send commands and show success after the bridge reports board acknowledgement. Lamps 1, 2, and 3 use GPIO 23, 19, and 18 respectively. The ADC lower threshold must be below the upper threshold.
- **Session energy** is estimated using prototype hardware assumptions. The separate what-if model uses a user-entered wattage per lamp, number of hours, and average duty. Its defaults, including 10 W per lamp, are only a hypothetical street-scale scenario.
- **Simulate failure** sets the selected output to zero and marks the corresponding lamp in the Live scene. Hardware mode sends the test to the ESP32. Offline mode applies it to the virtual board. **Restore lamp** releases the test and returns to the current target.

## Rebuild the dashboard

The shipped `index.html` includes Three.js and runs immediately. To change the layout or model, edit `src/dashboard.html` or `src/neighborhood.js`, then run `npm install` and `npm run build` from this directory. The build embeds the scene into the HTML returned by both the gateway and Node-RED.

## Calibrate the 220 Ω light divider

1. With live telemetry, open **Calibrate the light sensor**. Cover the LDR, select **Capture dark**, and hold the condition until the dashboard records three fresh readings.
2. Illuminate the LDR, select **Capture bright**, and hold the new condition. Each capture uses the median of three readings whose range is at most 5 ADC counts.
3. A bright reading at least 12 ADC counts above dark produces proposed thresholds 35% and 65% into the observed span. Review the numeric fields and select **Apply thresholds** to send the thresholds to the board. Manual entry is also available. Values shown as placeholders are provisional, and the dashboard reports the current thresholds separately when the board supplies them.

## Node-RED

1. Start the Python gateway on the host running Node-RED. For Wi-Fi / MQTT, the ESP32 hosts the private broker and the Python bridge connects to it. For USB serial, leave the serial port open only in the gateway.
2. In Node-RED, choose **Import**, select `node-red-flow.json`, and deploy the imported **StreetTwin** tab. The flow uses core HTTP nodes and the gateway supplies the board transport.
3. Open [http://127.0.0.1:1880/streettwin](http://127.0.0.1:1880/streettwin). Node-RED serves the dashboard and proxies telemetry, CSV download, board commands, and simulated fault actions to the Python bridge. Existing Node-RED flows should leave `/streettwin` and the StreetTwin `/api` endpoints available.
4. For a different reachable bridge URL, set the `STREETTWIN_BRIDGE_URL` environment variable before starting Node-RED, or edit **Build bridge request**. Use a base URL, such as `http://127.0.0.1:8765`, without a path. For this local prototype, set uiHost to 127.0.0.1 in the Node-RED settings before deploying. The flow exposes board command endpoints to clients allowed to reach its HTTP routes.

