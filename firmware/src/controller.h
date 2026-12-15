#pragma once

#include <cstdint>
#include <cstring>

class Controller {
public:
    void sample(int rawLight, bool motion, uint32_t now) {
        if (!initialized_) {
            filteredLight_ = static_cast<float>(rawLight);
            night_ = filteredLight_ < (nightThreshold_ + dayThreshold_) / 2;
            initialized_ = true;
        } else {
            filteredLight_ += (rawLight - filteredLight_) / 8.0f;
        }

        if (filteredLight_ <= nightThreshold_) night_ = true;
        if (filteredLight_ >= dayThreshold_) night_ = false;

        motion_ = motion;
        if (motion_) {
            lastMotion_ = now;
            motionHeld_ = true;
        } else if (motionHeld_ && now - lastMotion_ >= motionHoldMs) {
            motionHeld_ = false;
        }
    }

    bool command(const char* line) {
        if (std::strncmp(line, "FAULT ", 6) == 0) {
            if (line[6] < '0' || line[6] > '3' || line[7] != '\0') return false;
            faultLamp_ = line[6] - '0';
            return true;
        }
        if (std::strcmp(line, "AUTO") == 0) {
            for (int& overrideDuty : overrides_) overrideDuty = -1;
            return true;
        }

        if (std::strncmp(line, "SET ", 4) == 0) {
            int index;
            int percent;
            if (!readPair(line + 4, index, percent) || index < 1 || index > 3 || percent > 100) {
                return false;
            }
            overrides_[index - 1] = percent;
            return true;
        }

        if (std::strncmp(line, "THRESH ", 7) == 0) {
            int low;
            int high;
            return readPair(line + 7, low, high) && thresholds(low, high);
        }

        return false;
    }

    int duty(unsigned index) const {
        return index + 1 == faultLamp_ ? 0 : target(index);
    }

    unsigned faultLamp() const { return faultLamp_; }

    int target(unsigned index) const {
        if (overrides_[index] >= 0) return overrides_[index];
        if (!night_) return 0;
        return motionHeld_ ? 100 : 25;
    }

    bool manual() const {
        for (const int overrideDuty : overrides_) {
            if (overrideDuty >= 0) return true;
        }
        return false;
    }

    bool thresholds(int low, int high) {
        if (low < 0 || high > 4095 || low >= high) return false;
        nightThreshold_ = low;
        dayThreshold_ = high;
        return true;
    }

    int low() const { return nightThreshold_; }
    int high() const { return dayThreshold_; }
    int light() const { return static_cast<int>(filteredLight_ + 0.5f); }
    bool motion() const { return motion_; }
    bool night() const { return night_; }

private:
    static constexpr uint32_t motionHoldMs = 5000;

    static bool readNumber(const char*& input, int& value) {
        if (*input < '0' || *input > '9') return false;
        value = 0;
        while (*input >= '0' && *input <= '9') {
            value = value * 10 + (*input++ - '0');
            if (value > 4095) return false;
        }
        return true;
    }

    static bool readPair(const char* input, int& first, int& second) {
        return readNumber(input, first) && *input++ == ' ' &&
               readNumber(input, second) && *input == '\0';
    }

    float filteredLight_ = 0;
    int nightThreshold_ = 35;
    int dayThreshold_ = 100;
    int overrides_[3] = {-1, -1, -1};
    unsigned faultLamp_ = 0;
    uint32_t lastMotion_ = 0;
    bool motion_ = false;
    bool motionHeld_ = false;
    bool night_ = false;
    bool initialized_ = false;
};

