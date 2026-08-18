#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>

#include "Lifecycle.h"

namespace {

const char* stateName(AppState state) {
	switch (state) {
	case AppState::Clock:
		return "Clock";
	case AppState::Countdown:
		return "Countdown";
	}

	return "Unknown";
}

const char* faceName(FaceId face) {
	switch (face) {
	case FaceId::None:
		return "None";
	case FaceId::Face1:
		return "Face1";
	case FaceId::Face2:
		return "Face2";
	case FaceId::Face3:
		return "Face3";
	case FaceId::Face4:
		return "Face4";
	}

	return "Unknown";
}

FaceId faceFromNumber(int faceNumber) {
	if (faceNumber < 1 || faceNumber > 4) {
		return FaceId::None;
	}

	return static_cast<FaceId>(faceNumber);
}

void printDuration(uint32_t durationMs) {
	const uint32_t totalSeconds = durationMs / 1000UL;
	const uint32_t minutes = totalSeconds / 60UL;
	const uint32_t seconds = totalSeconds % 60UL;

	std::cout << std::setfill('0') << std::setw(2) << minutes
			  << ':' << std::setw(2) << seconds << std::setfill(' ');
}

void printState(const Lifecycle& lifecycle) {
	std::cout << "state: " << stateName(lifecycle.state()) << '\n';
	std::cout << "active face: " << faceName(lifecycle.activeFace()) << '\n';
	std::cout << "remaining: ";
	printDuration(lifecycle.remainingMs());
	std::cout << "\n";
}

void printHelp() {
	std::cout << "Commands:\n"
			  << "  face 1..4  simulate a stable timing face\n"
			  << "  state      print the current lifecycle state\n"
			  << "  help       print this command list\n"
			  << "  quit       exit the simulator\n";
}

} // namespace

int main() {
	Lifecycle lifecycle(DeviceConfig{});

	std::cout << "Cube Pomodoro lifecycle simulator\n";
	printHelp();
	printState(lifecycle);

	std::string line;
	while (std::cout << "> " && std::getline(std::cin, line)) {
		std::istringstream input(line);
		std::string command;
		input >> command;

		if (command == "face") {
			int faceNumber = 0;
			input >> faceNumber;
			const FaceId face = faceFromNumber(faceNumber);

			if (face == FaceId::None) {
				std::cout << "error: face must be 1, 2, 3, or 4\n";
				continue;
			}

			const Effects effects = lifecycle.onStableFace(face);
			std::cout << "event: " << faceName(face) << " became stable\n";
			if (effects.countdownStarted) {
				std::cout << "effect: countdown started for ";
				printDuration(effects.durationMs);
				std::cout << "\n";
			}
			printState(lifecycle);
		} else if (command == "state") {
			printState(lifecycle);
		} else if (command == "help") {
			printHelp();
		} else if (command == "quit" || command == "exit") {
			break;
		} else if (!command.empty()) {
			std::cout << "error: unknown command; type help\n";
		}
	}

	return 0;
}
