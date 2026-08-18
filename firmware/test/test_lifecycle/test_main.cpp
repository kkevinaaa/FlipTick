#include <unity.h>

#include <Lifecycle.h>

#ifdef ARDUINO
#include <Arduino.h>
#endif

void setUp() {}

void tearDown() {}

void test_face_1_starts_five_minute_countdown() {
	Lifecycle lifecycle(DeviceConfig{});

	const Effects effects = lifecycle.onStableFace(FaceId::Face1);

	TEST_ASSERT_EQUAL_UINT8(
		static_cast<uint8_t>(AppState::Countdown),
		static_cast<uint8_t>(lifecycle.state())
	);
	TEST_ASSERT_EQUAL_UINT8(
		static_cast<uint8_t>(FaceId::Face1),
		static_cast<uint8_t>(lifecycle.activeFace())
	);
	TEST_ASSERT_EQUAL_UINT32(5UL * 60UL * 1000UL, lifecycle.remainingMs());
	TEST_ASSERT_TRUE(effects.countdownStarted);
	TEST_ASSERT_EQUAL_UINT32(5UL * 60UL * 1000UL, effects.durationMs);
}

int runLifecycleTests() {
	UNITY_BEGIN();
	RUN_TEST(test_face_1_starts_five_minute_countdown);
	return UNITY_END();
}

#ifdef ARDUINO
void setup() {
	delay(2000);
	runLifecycleTests();
}

void loop() {}
#else
int main() {
	return runLifecycleTests();
}
#endif
