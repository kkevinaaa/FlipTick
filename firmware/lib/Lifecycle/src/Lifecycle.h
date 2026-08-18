#pragma once

#include <stdint.h>

enum class AppState : uint8_t {
	Clock,
	Countdown,
};

enum class FaceId : uint8_t {
	None = 0,
	Face1 = 1,
	Face2 = 2,
	Face3 = 3,
	Face4 = 4,
};

struct DeviceConfig {
	uint32_t faceDurationMs[4] = {
		5UL * 60UL * 1000UL,
		10UL * 60UL * 1000UL,
		25UL * 60UL * 1000UL,
		60UL * 60UL * 1000UL,
	};
};

struct Effects {
	bool countdownStarted = false;
	uint32_t durationMs = 0;
};

class Lifecycle {
public:
	explicit Lifecycle(DeviceConfig config);

	Effects onStableFace(FaceId face);

	AppState state() const;
	FaceId activeFace() const;
	uint32_t remainingMs() const;

private:
	uint32_t durationFor(FaceId face) const;

	DeviceConfig config_;
	AppState state_ = AppState::Clock;
	FaceId activeFace_ = FaceId::None;
	uint32_t remainingMs_ = 0;
};
