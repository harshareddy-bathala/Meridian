# Fixed 137 MHz receive circuit

**Indoor bench proposal pending part selection and measurement (D-402).**
This drawing defines the connections for the two radio trays. Use a
receive-only USB SDR, a filtered low-noise amplifier with a separate DC
input, and a fixed QFH with a matched coax feed. No motors, control GPIO,
RF output or bias supply from the receiver enter this circuit.

## Signal connections

```text
  QFH feed       amplifier tray             feedline               receiver tray
              ┌─────────────────┐                               ┌───────────────┐
   50 Ω ── J1 ── IN   U1    OUT ── J2 ── W1 ── J3 ── DC1 ── J4 ── RF IN    U2   │
              │  filter + LNA   │                               │          USB ─── W2 ── Pi 5
              │    V+     GND   │                               └───────────────┘
              └────┬───────┬────┘
                   │       │
                 V_LNA    0V
```

| Net | Ends | Connection to verify on the selected parts |
|---|---|---|
| RF input | J1 centre ↔ U1 IN | Matched 50 Ω antenna feed, filter passband covering the assigned channel |
| RF output | U1 OUT ↔ J2 centre | Short 50 Ω connection at the antenna end |
| Feedline | J2 ↔ J3 | 50 Ω coax W1, including the mated connector lengths |
| Receiver input | J3 ↔ DC1 ↔ J4 ↔ U2 RF IN | Inline 50 Ω inner-conductor DC block specified for 137 MHz. Leave any SDR bias option disabled |
| RF returns | J1 and J2 shells ↔ U1 RF ground, W1 braid ↔ J3 and J4 shells ↔ U2 RF ground | Check shell continuity through inline parts. Follow U1's ground connections |
| Data and receiver power | U2 USB ↔ W2 ↔ Pi USB host | Short, shielded data cable. Verify the receiver current against the Pi's available USB budget with storage and cooler fitted |

The fixed antenna end and Pi end are separate so the receiver's USB cable can
stay short. DC1 isolates the coax centre conductor. The cable shields still
connect the ends. The proposed radio trays are mechanical supports. Use
shielded modules where required and check the noise floor beside the Pi.

## Amplifier power

The trial circuit assumes a module with a dedicated regulated 5 V input and
common RF and supply ground. Select a compatible module and confirm the
allowed voltage, polarity, current and bypass network before assembling.
A module powered only over coax would require a different circuit.

```text
  J5.1  +5 V bench ── F1 ── SW1 ── TP1 ──┬──────────┬──── U1 V+
                                        │          │
                                    C1 10 µF   C2 100 nF
                                        │          │
  J5.2  return ──────────────────── TP2 ──┴──────────┴──── U1 GND
```

Use a keyed low-voltage input J5, a series fuse F1, a local switch SW1 and
an independently current-limited bench supply. C1 and C2 are trial ceramic
bypass values at the module's DC pins. Select the fuse, wiring, supply limit
and capacitor ratings from the actual module's steady current, inrush and
voltage limits. TP1 and TP2 measure the voltage delivered at U1. The Pi has
its own USB-C supply. Leave its 5 V header disconnected from J5.

## Before accepting a fit

1. With power disconnected, identify every mating connector, check the
   supply polarity, verify the RF returns and confirm that DC1 is open
   centre to centre. A loop antenna can have DC continuity at its feed.
2. Keep the SDR disconnected. Check the supply and then U1's current and
   terminal voltage against its datasheet. Verify the receiver-facing side
   of DC1 with a meter before attaching U2.
3. Compare passive reception and filtered reception at the same tuner
   settings. Check for clipping and extra noise with the Pi and cooler
   running. Keep bench notes outside the observation store.
4. Record the selected modules, measured dimensions, connector clearances
   and current before freezing the trays. Outdoor mounting, weather sealing,
   surge protection and site bonding remain a separate installation review
   under [the station design](../docs/PROJECT.md#15-station-overview).
