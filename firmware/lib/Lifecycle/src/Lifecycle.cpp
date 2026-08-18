#include "Lifecycle.h"

Lifecycle::Lifecycle(DeviceConfig config)
	: config_(config) {}

Effects Lifecycle::onStableFace(FaceId face) {
	Effects effects{};
	const uint32_t durationMs = durationFor(face);

	if (durationMs == 0) {
		return effects;
	}

	// Take a duration snapshot so later setting changes do not alter this timer.
	activeFace_ = face;
	remainingMs_ = durationMs;
	state_ = AppState::Countdown;

	effects.countdownStarted = true;
	effects.durationMs = durationMs;
	return effects;
}

AppState Lifecycle::state() const {
	return state_;
}

FaceId Lifecycle::activeFace() const {
	return activeFace_;
}

uint32_t Lifecycle::remainingMs() const {
	return remainingMs_;
}

uint32_t Lifecycle::durationFor(FaceId face) const {
	const uint8_t faceNumber = static_cast<uint8_t>(face);

	if (faceNumber < 1 || faceNumber > 4) {
		return 0;
	}

	return config_.faceDurationMs[faceNumber - 1];
}
