# rotary-pulse-valve

A chopper disc that turns a vacuum tank into an oscillating pressure
source — an attempt at air-pulse-style stimulation from a machine built
out of solenoids.

Separate from the vacuum harness on purpose: this is mostly a printed
part and a pile of measurements, and the rig that characterises the
harness's safety code must not import it.

- `docs/` — the design
- `cad/`  — disc, plenum, port plate, motor mount
- `rig/`  — bench program: drive the motor, log raw ADC counts
- `data/` — measurements (gitignored)

**Status:** design only. Nothing built, nothing measured.

**The headline finding:** a bank of interleaved solenoids cannot raise the
pulse frequency, because the valves share one cup and a chamber can only
be in one state at a time. A spinning disc has no switching time at all.

See `docs/2026-12-25-rotary-chopper-design.md`.
