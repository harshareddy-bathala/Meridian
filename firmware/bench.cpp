// Host harness for the bench proposal. Simulated positions only.
#include <cstdio>
#include "rotator/bench.h"

int main() {
  SimulatedRotator simulated;
  for (int byte; (byte = std::getchar()) != EOF;) {
    if (const char* reply = simulated.receive(static_cast<char>(byte))) {
      std::puts(reply);
      std::fflush(stdout);
    }
  }
  return std::ferror(stdin) ? 1 : 0;
}
