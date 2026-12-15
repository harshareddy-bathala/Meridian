// Uno R4 WiFi bench proposal. Every position is simulated (D-401).
#include "bench.h"

SimulatedRotator simulated;

void setup() {
  Serial.begin(9600);
}

void loop() {
  int byteRead = Serial.read();
  if (byteRead < 0) return;
  if (const char* reply = simulated.receive(static_cast<char>(byteRead))) {
    Serial.print(reply);
    Serial.write('\n');
  }
}
