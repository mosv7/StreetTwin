#include "network.h"

#include <Arduino.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <PicoMQTT.h>
#include <WiFi.h>

namespace {
constexpr char telemetryTopic[] = "course/team1/street25/telemetry";
constexpr char commandTopic[] = "course/team1/street25/cmd";
constexpr char stateTopic[] = "course/team1/street25/state";
constexpr uint32_t wifiRetryMs = 15000;


constexpr char storageNamespace[] = "streettwin";
constexpr char networkKey[] = "hostnet";


QueueHandle_t configQueue;
QueueHandle_t telemetryQueue;
QueueHandle_t statusQueue;
QueueHandle_t commandQueue;
QueueHandle_t ackQueue;


class Broker : public PicoMQTT::Server {
public:
    explicit Broker(WiFiServer& socket) : PicoMQTT::Server(socket) {}

    void setCredentials(const NetworkConfig& config) {
        strlcpy(username_, config.mqttUser, sizeof(username_));
        strlcpy(password_, config.mqttPassword, sizeof(password_));
        clients.clear();
    }

protected:
    PicoMQTT::ConnectReturnCode auth(const char*, const char* username, const char* password) override {
        if (mqttCredentialsMatch(username_, password_, username, password)) {
            return PicoMQTT::CRC_ACCEPTED;
        }
        return PicoMQTT::CRC_NOT_AUTHORIZED;
    }

private:
    char username_[65]{};
    char password_[65]{};
};

WiFiServer mqttSocket(1883, 4);
Broker mqtt(mqttSocket);

void sendAck(const RemoteAck& ack) {
    JsonDocument json;
    json["type"] = "ack";
    json["cmd"] = ack.command.line;
    json["ok"] = ack.ok;
    if (ack.command.id[0]) json["id"] = ack.command.id;

    char message[384];
    const size_t length = serializeJson(json, message);
    mqtt.publish(stateTopic, static_cast<const void*>(message), length, 0, false, 0);
}

void onCommand(char* topic, void* payload, size_t length) {
    if (std::strcmp(topic, commandTopic) != 0 || length > 240) return;

    JsonDocument json;
    RemoteCommand command{};
    if (deserializeJson(json, static_cast<const char*>(payload), length)) {
        sendAck({command, false});
        return;
    }

    const char* name = json["cmd"] | "";
    const char* id = json["id"] | "";
    strlcpy(command.id, id, sizeof(command.id));
    const bool set = std::strcmp(name, "SET") == 0;
    const bool threshold = std::strcmp(name, "THRESH") == 0;
    if (set || threshold) {
        const JsonVariantConst first = json[set ? "lamp" : "low"];
        const JsonVariantConst second = json[set ? "percent" : "high"];
        if (!first.is<int>() || !second.is<int>()) {
            strlcpy(command.line, name, sizeof(command.line));
            sendAck({command, false});
            return;
        }
        snprintf(command.line, sizeof(command.line), "%s %d %d", name, first.as<int>(), second.as<int>());
    } else if (std::strncmp(name, "SET ", 4) == 0 ||
               std::strncmp(name, "FAULT ", 6) == 0 ||
               std::strncmp(name, "THRESH ", 7) == 0 ||
               std::strcmp(name, "AUTO") == 0) {
        if (strlcpy(command.line, name, sizeof(command.line)) >= sizeof(command.line)) {
            sendAck({{}, false});
            return;
        }
    } else {
        sendAck({command, false});
        return;
    }

    if (xQueueSend(commandQueue, &command, 0) != pdPASS) sendAck({command, false});
}

void runNetwork(void*) {
    WiFi.persistent(false);
    mqtt.socket_timeout_millis = 1000;
    mqtt.subscribe(commandTopic, onCommand, 240);
    NetworkConfig active{};
    uint32_t lastWifiAttempt = 0;
    bool listening = false;
    bool apStarted = false;

    for (;;) {
        const uint32_t now = millis();
        NetworkConfig incoming{};
        if (xQueueReceive(configQueue, &incoming, 0) == pdPASS) {
            mqttSocket.stop();
            listening = false;
            mqtt.setCredentials(incoming);
            WiFi.mode(WIFI_OFF);
            active = incoming;
            apStarted = false;
            if (active.ap) {
                WiFi.mode(WIFI_AP);
                apStarted = WiFi.softAP(active.ssid, active.wifiPassword);
            } else {
                WiFi.mode(WIFI_STA);
                WiFi.setAutoReconnect(true);
                lastWifiAttempt = now - wifiRetryMs;
            }
        }

        NetworkStatus status{};
        status.configured = active.ssid[0] != '\0';
        status.ap = active.ap;
        if (active.ap) {
            const IPAddress address = WiFi.softAPIP();
            status.wifi = apStarted && address != IPAddress(0, 0, 0, 0);
            if (status.wifi) strlcpy(status.ip, address.toString().c_str(), sizeof(status.ip));
        } else {
            status.wifi = WiFi.status() == WL_CONNECTED;
            if (status.wifi) {
                strlcpy(status.ip, WiFi.localIP().toString().c_str(), sizeof(status.ip));
                status.rssi = WiFi.RSSI();
            } else if (status.configured && now - lastWifiAttempt >= wifiRetryMs) {
                lastWifiAttempt = now;
                WiFi.begin(active.ssid, active.wifiPassword);
            }
        }

        if (status.wifi && !listening) {
            mqtt.begin();
            listening = static_cast<bool>(mqttSocket);
        }
        if (!status.wifi && listening) {
            mqttSocket.stop();
            listening = false;
        }

        status.mqtt = listening;
        xQueueOverwrite(statusQueue, &status);
        if (listening) {
            mqtt.loop();
            char frame[telemetryCapacity];
            if (xQueueReceive(telemetryQueue, frame, 0) == pdPASS) mqtt.publish(telemetryTopic, frame);
            RemoteAck ack{};
            while (xQueueReceive(ackQueue, &ack, 0) == pdPASS) sendAck(ack);
        }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}
}  // namespace

void startNetwork() {
    configQueue = xQueueCreate(1, sizeof(NetworkConfig));
    telemetryQueue = xQueueCreate(1, telemetryCapacity);
    statusQueue = xQueueCreate(1, sizeof(NetworkStatus));
    commandQueue = xQueueCreate(4, sizeof(RemoteCommand));
    ackQueue = xQueueCreate(4, sizeof(RemoteAck));
    if (!configQueue || !telemetryQueue || !statusQueue || !commandQueue || !ackQueue) return;

    Preferences preferences;
    NetworkConfig config{};
    if (preferences.begin(storageNamespace, true) &&
        preferences.getBytes(networkKey, &config, sizeof(config)) == sizeof(config)) {
        xQueueOverwrite(configQueue, &config);
    }
    preferences.end();
    xTaskCreatePinnedToCore(runNetwork, "streettwin-net", 8192, nullptr, 1, nullptr, 0);
}

bool provisionNetwork(const char* line) {
    NetworkConfig config{};
    if (!configQueue || !parseNetworkCommand(line, config)) return false;

    Preferences preferences;
    if (!preferences.begin(storageNamespace, false)) return false;
    const bool saved = preferences.putBytes(networkKey, &config, sizeof(config)) == sizeof(config);
    preferences.end();
    return saved && xQueueOverwrite(configQueue, &config) == pdPASS;
}

NetworkStatus networkStatus() {
    NetworkStatus status{};
    if (statusQueue) xQueuePeek(statusQueue, &status, 0);
    return status;
}

void queueTelemetry(const char* frame) {
    if (telemetryQueue) xQueueOverwrite(telemetryQueue, frame);
}

bool receiveRemoteCommand(RemoteCommand& command) {
    return commandQueue && xQueueReceive(commandQueue, &command, 0) == pdPASS;
}

void sendRemoteAck(const RemoteCommand& command, bool ok) {
    const RemoteAck ack{command, ok};
    if (ackQueue) xQueueSend(ackQueue, &ack, 0);
}


