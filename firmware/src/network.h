#pragma once

#include "network_config.h"

constexpr size_t telemetryCapacity = 192;

struct NetworkStatus {
    bool configured;
    bool ap;
    bool wifi;
    bool mqtt;
    char ip[16];
    int rssi;
};

struct RemoteCommand {
    char line[80];
    char id[40];
};

struct RemoteAck {
    RemoteCommand command;
    bool ok;
};

void startNetwork();
bool provisionNetwork(const char* line);
NetworkStatus networkStatus();
void queueTelemetry(const char* frame);
bool receiveRemoteCommand(RemoteCommand& command);
void sendRemoteAck(const RemoteCommand& command, bool ok);
