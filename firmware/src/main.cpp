#include <Arduino.h>
#include <Preferences.h>

#include "controller.h"
#include "network.h"

namespace {
constexpr uint8_t ldrPin = 34;
constexpr uint8_t pirPin = 27;
constexpr uint8_t lampPins[] = {23, 19, 18};
constexpr unsigned lampCount = sizeof(lampPins) / sizeof(lampPins[0]);
constexpr unsigned sampleIntervalMs = 40;
constexpr unsigned telemetryIntervalMs = 500;
constexpr unsigned pwmFrequency = 1000;
constexpr unsigned pwmBits = 10;
constexpr unsigned pwmMax = (1u << pwmBits) - 1;

Controller controller;
Preferences calibration;
bool calibrationOpen = false;
int rawLight = 0;
uint32_t lastStatus = 0;
uint32_t lastSample = 0;
uint32_t lastTelemetry = 0;
uint32_t sequence = 0;
int appliedDuty[lampCount] = {-1, -1, -1};

void applyLamps() {
    for (unsigned index = 0; index < lampCount; ++index) {
        const int duty = controller.duty(index);
        if (duty != appliedDuty[index]) {
            ledcWrite(index, (duty * pwmMax + 50) / 100);
            appliedDuty[index] = duty;
        }
    }
}

void acknowledge(const char* line, bool ok) {
    Serial.print("{\"type\":\"ack\",\"cmd\":\"");
    for (const char* character = line; *character; ++character) {
        const unsigned char value = *character;
        if (value == '"' || value == '\\') {
            Serial.write('\\');
            Serial.write(value);
        } else if (value < 32 || value > 126) {
            Serial.printf("\\u%04x", static_cast<unsigned>(value));
        } else {
            Serial.write(value);
        }
    }
    Serial.printf("\",\"ok\":%s}\n", ok ? "true" : "false");
}

void publishStatus() {
    const NetworkStatus status = networkStatus();
    Serial.printf(
        "{\"type\":\"status\",\"host\":\"%s\",\"wifi\":%s,\"mqtt\":%s,\"ip\":\"%s\","
        "\"rssi\":%d,\"raw\":%d,\"low\":%d,\"high\":%d}\n",
        status.configured ? (status.ap ? "ap" : "sta") : "off",
        status.wifi ? "true" : "false", status.mqtt ? "true" : "false", status.ip,
        status.rssi, rawLight, controller.low(), controller.high());
}

bool handleControl(const char* line) {
    const int oldLow = controller.low();
    const int oldHigh = controller.high();
    if (!controller.command(line)) return false;
    if (std::strncmp(line, "THRESH ", 7) == 0) {
        const uint32_t encoded = (static_cast<uint32_t>(controller.high()) << 16) | controller.low();
        if (!calibrationOpen || calibration.putUInt("thresholds", encoded) != sizeof(encoded)) {
            controller.thresholds(oldLow, oldHigh);
            return false;
        }
    }
    applyLamps();
    return true;
}

void receiveCommands() {
    static char line[530];
    static size_t length = 0;
    static bool invalid = false;

    // Bound work in each loop so serial input cannot starve sensor sampling.
    for (unsigned count = 0; count < 80 && Serial.available(); ++count) {
        const char value = static_cast<char>(Serial.read());
        if (value == '\n') {
            if (length > 0 && line[length - 1] == '\r') --length;
            line[length] = '\0';
            if (length > 0 || invalid) {
                if (const char* name = networkCommandName(line)) {
                    acknowledge(name, !invalid && provisionNetwork(line));
                    memset(line, 0, sizeof(line));
                } else if (!invalid && std::strcmp(line, "CAL") == 0) {
                    publishStatus();
                    acknowledge("CAL", true);
                } else {
                    acknowledge(line, !invalid && handleControl(line));
                }
            }
            length = 0;
            invalid = false;
        } else if (value == '\0' || length == sizeof(line) - 1) {
            invalid = true;
        } else if (!invalid) {
            line[length++] = value;
        }
    }
}

void publishTelemetry(uint32_t now) {
    char frame[telemetryCapacity]{};
    snprintf(frame, sizeof(frame),
        "{\"type\":\"telemetry\",\"seq\":%lu,\"ms\":%lu,\"ldr\":%d,\"raw\":%d,\"low\":%d,\"high\":%d,"
        "\"motion\":%s,\"night\":%s,\"mode\":\"%s\",\"duty\":[%d,%d,%d],"
        "\"target\":[%d,%d,%d],\"fault\":%u}",
        static_cast<unsigned long>(++sequence), static_cast<unsigned long>(now),
        controller.light(), rawLight, controller.low(), controller.high(), controller.motion() ? "true" : "false",
        controller.night() ? "true" : "false", controller.manual() ? "manual" : "auto",
        appliedDuty[0], appliedDuty[1], appliedDuty[2],
        controller.target(0), controller.target(1), controller.target(2), controller.faultLamp());
    Serial.print(frame);
    Serial.write('\n');
    queueTelemetry(frame);
}

void sampleSensors(uint32_t now) {
    rawLight = analogRead(ldrPin);
    controller.sample(rawLight, digitalRead(pirPin) == HIGH, now);
    applyLamps();
    lastSample = now;
}
}  // namespace

void setup() {
    Serial.begin(115200);
    pinMode(ldrPin, INPUT);
    pinMode(pirPin, INPUT_PULLDOWN);
    analogReadResolution(12);
    analogSetPinAttenuation(ldrPin, ADC_0db);

    for (unsigned index = 0; index < lampCount; ++index) {
        ledcSetup(index, pwmFrequency, pwmBits);
        ledcAttachPin(lampPins[index], index);
    }
    calibrationOpen = calibration.begin("streettwin", false);
    if (calibrationOpen) {
        const uint32_t encoded = calibration.getUInt("thresholds", 0);
        controller.thresholds(encoded & 0xffff, encoded >> 16);
    }
    sampleSensors(millis());
    startNetwork();
}

void loop() {
    const uint32_t now = millis();
    if (now - lastSample >= sampleIntervalMs) sampleSensors(now);
    receiveCommands();
    RemoteCommand remote{};
    if (receiveRemoteCommand(remote)) sendRemoteAck(remote, handleControl(remote.line));
    if (now - lastStatus >= 2000) {
        publishStatus();
        lastStatus = now;
    }
    if (now - lastTelemetry >= telemetryIntervalMs) {
        publishTelemetry(now);
        lastTelemetry = now;
    }
    delay(1);
}


