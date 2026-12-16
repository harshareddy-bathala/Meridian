# Simulated rotator bench

**Hardware proposal pending parts and bench measurements (D-401).** The Uno
R4 WiFi sketch remembers a pair of angles in RAM. Every reply is simulated.
Nothing here moves a motor, drives a pin, uses Wi-Fi or controls a radio.
Keep it separate from a live station and from observation data.

## Interfaces

- Hamlib owns the serial protocol. Its EasyComm II backend (model 202) sends
  a paired position, reads each axis separately and stops both axes. Use
  9,600 baud. The sketch uses USB serial and sends no startup banner.
- The [parser library](https://github.com/yapiolibs/hamlib-rotctl-easycomm-parser/tree/e9d0ef3c17c492cc0c0d749c286ee74b1b870c6f)
  tokenizes lines, parses commands and formats the replies. Only a complete pair
  in Hamlib's one-decimal format changes the simulated position. Azimuth spans
  0–360° and elevation 0–90°. Reset returns both to zero. Stop leaves them
  unchanged because the simulated change is instantaneous.
- Unknown commands and malformed pairs have no effect. After overflow the
  sketch discards the remainder of the line. The serial link carries only
  standard replies, so keep the port dedicated to this simulated bench.

## Reproduce the build

On Linux, install Arduino CLI, a C and C++17 compiler, curl, tar, coreutils
and diff. From the repository root run

```sh
arduino-cli core update-index
arduino-cli core install arduino:renesas_uno@1.6.0
firmware/check.sh
```

The script checks a pinned archive against its SHA-256, supplies Arduino
library metadata in a temporary directory, runs the same C++ handler on the
host against a fixed transcript and compiles for `arduino:renesas_uno:unor4wifi`.
It never uploads. For an offline repeat, install the core first and set
`PARSER_ARCHIVE` to the downloaded archive. The digest check still runs.

## Exercise the whole simulated path

Install Hamlib's `rotctld` on the test host and run from the repository root

```sh
uv run --frozen bash firmware/check.sh --hamlib
```

This connects the opt-in `BenchRotator` to a dedicated loopback daemon, through
a Linux pseudo-terminal to the compiled handler. It tries three simulated
positions and closes both processes. No real serial port is opened. The
[Hamlib daemon interface](https://manpages.debian.org/unstable/libhamlib-utils/rotctld.1.en.html)
is limited here to set (`P`), query (`p`) and stop (`S`).

The caller provides a function from `CapturePlan` to one azimuth/elevation
pair in degrees. Preparation sends the target at 0.1° resolution and accepts a
readback within 0.05° of it, so a rotctld that prints more digits still agrees.
A failed prepare refuses the capture, and so does any error the caller's
function raises. Release logs any unconfirmed stop.
Each exchange has a one-second deadline. The adapter has no station setting
or default port. The fixed antenna keeps `NullRotator`. Continuous tracking
needs a pointing source and measured slew times first (D-066, D-126).
