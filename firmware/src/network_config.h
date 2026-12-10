#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

struct NetworkConfig {
    char ssid[33];
    char wifiPassword[65];
    char mqttUser[65];
    char mqttPassword[65];
    bool ap;
};

inline const char* networkCommandName(const char* line) {
    if (std::strncmp(line, "HOSTNET", 7) == 0 && (line[7] == ' ' || line[7] == '\0')) return "HOSTNET";
    if (std::strncmp(line, "HOSTAP", 6) == 0 && (line[6] == ' ' || line[6] == '\0')) return "HOSTAP";
    if (std::strncmp(line, "NET", 3) == 0 && (line[3] == ' ' || line[3] == '\0')) return "NET";
    return nullptr;
}

inline int hexDigit(char digit) {
    if (digit >= '0' && digit <= '9') return digit - '0';
    if (digit >= 'a' && digit <= 'f') return digit - 'a' + 10;
    if (digit >= 'A' && digit <= 'F') return digit - 'A' + 10;
    return -1;
}

inline bool readHexToken(const char*& input, char* output, size_t capacity, bool allowEmpty) {
    size_t written = 0;
    if (allowEmpty && input[0] == '-' && input[1] == ' ') {
        ++input;
    } else {
        while (*input != ' ' && *input != '\0') {
            const int high = hexDigit(*input++);
            if (high < 0 || *input == '\0') return false;
            const int low = hexDigit(*input++);
            if (low < 0 || (high == 0 && low == 0) || written + 1 >= capacity) return false;
            output[written++] = static_cast<char>((high << 4) | low);
        }
    }
    output[written] = '\0';
    return written > 0 || allowEmpty;
}

inline bool parseNetworkCommand(const char* input, NetworkConfig& config) {
    const char* name = networkCommandName(input);
    if (!name || std::strcmp(name, "NET") == 0) return false;
    config.ap = std::strcmp(name, "HOSTAP") == 0;
    input += std::strlen(name);
    if (*input++ != ' ') return false;

    if (!readHexToken(input, config.ssid, sizeof(config.ssid), false) || *input++ != ' ' ||
        !readHexToken(input, config.wifiPassword, sizeof(config.wifiPassword), !config.ap) || *input++ != ' ' ||
        !readHexToken(input, config.mqttUser, sizeof(config.mqttUser), false) || *input++ != ' ' ||
        !readHexToken(input, config.mqttPassword, sizeof(config.mqttPassword), false) || *input != '\0') {
        return false;
    }
    const size_t passwordSize = std::strlen(config.wifiPassword);
    return config.ap ? passwordSize >= 8 && passwordSize <= 63 :
           passwordSize == 0 || passwordSize >= 8;
}

inline bool mqttCredentialsMatch(const char* expectedUser, const char* expectedPassword,
                                 const char* user, const char* password) {
    return user && password && expectedUser[0] && expectedPassword[0] &&
           std::strcmp(user, expectedUser) == 0 && std::strcmp(password, expectedPassword) == 0;
}
