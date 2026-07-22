#include <Arduino.h>

void setup() {
	Serial.begin(115200);
	delay(2000);

	Serial.println();
	Serial.println("Cube Pomodoro firmware start");
}

void loop() {
	// Product behavior will be integrated here after module validation.
	delay(1000);
}
