# Rotary Pulse Valve — design

A chopper disc that turns a vacuum tank into an oscillating pressure
source, to get air-pulse-style stimulation out of a machine built from
solenoids.

Date: 2026-12-25

---

## Why this exists

Commercial air-pulse toys (Womanizer, Satisfyer) produce a sensation
nothing in the vacuum harness can currently reproduce. The obvious fix —
switch the existing solenoids faster — does not work, for a reason worth
writing down so nobody tries it again:

**A chamber can only be in one state at a time.** To make pressure
oscillate, the cup must alternate between vacuum and atmosphere. So the
alternation rate is capped by how fast *one* valve completes open-then-shut.
Adding valves in parallel does not change that; they share one cup. A bank
of four interleaved solenoids buys thermal headroom and flow capacity, and
no frequency at all.

The valve's travel time is the whole ceiling. The parts list records
`<100ms response — typical for small solenoids`, which is a placeholder
rather than a measurement, but even an optimistic 20 ms gives about 25 Hz.

A spinning disc has no travel time, because nothing starts or stops. That
is the entire idea.

### What the research said

- **The patented air-pulse mechanism is valveless.** Novoluto's claims
  (Lenke) describe a flexible membrane deflected by a motor, piston or
  piezo, and state the device "has no valves"; the spec says the invention
  "avoids valves or pumps/compressors". When defended against prior art,
  the distinction argued was that the older art taught *cyclical vacuum* —
  which is what the harness is. Air-pulse and the harness are different
  machine classes, not fast and slow versions of one.
- **No operating frequency is published anywhere.** Not in the patents, not
  by the makers, not in any indexed teardown. The "50–240 Hz" figure in
  circulation traces to an uncited sales blog. **The target number is
  unknown, and finding it is part of this project.**
- **8–13 Hz is the one published number in the area.** van Netten et al.,
  *Arch Sex Behav* 2008;37(2):279-85, n=23: spectral analysis of rectal
  pressure found alpha-band (8–13 Hz) bursts during orgasm and not during
  imitation or failed attempts — the involuntary contraction rhythm. That
  is an *output* signature, not a known-good *input* frequency, and must
  not be confused for one. It is noted because the harness already covers
  that band.
- **Rotary chopping is established and unencumbered.** US 4,881,574,
  "Enclosed rotary disc air pulser", US Dept. of Energy, filed 1988-08-12,
  granted 1989-11-21, status expired. It ran at 18–120 cycles per *minute*
  because it was an industrial pulser, but the mechanism is this one, and
  it is free to copy. Its sealing answer: planar stainless discs sealing on
  the **periphery**, not the face, with O-rings only as static seals.

---

## Goals

- Produce a controllable pressure oscillation in the clitoral insert at a
  frequency set by a single analogue input, continuously variable from a
  few Hz to several hundred.
- **Find the frequency that actually matters**, by measurement, since no
  published figure exists.
- Leave the existing machine's safety behaviour exactly as it is.

## Non-goals

- Reproducing a Womanizer. That is a membrane device; this is not one.
- Positive pressure. Ruled out: vacuum and vent to atmosphere only.
- Integration with the agent harness. Not until there are measurements.

## Anti-goals

Things that would make this a failure even if it worked:

- **Any weakening of the power-loss vent.** The solenoids venting when they
  lose power is the machine's only hardware safety guarantee.
- A part that can hold vacuum on a body when the power is off.
- Numbers in the harness derived from this rig's arithmetic rather than its
  measurements.

---

## Constraints

- Vacuum and vent to atmosphere only. No positive pressure anywhere.
- Must not modify the existing SOL4/SOL5 behaviour.
- Printable and purchasable parts.
- Pressure measured by the existing MCP3008 on SPI0; the insert is ch2.
- The insert is 16.0 cm³ (Cylinder) or 30.2 cm³ (Chamber).

---

## Approaches considered

**1. Interleaved solenoid bank** — four or eight valves fired out of phase.
Rejected: it multiplies valve events, not chamber alternations, because the
valves share one cup. Real benefit is thermal, which is not the problem.

**2. Speaker exciter on a membrane, riding a vacuum offset** — the actual
patented mechanism, made to obey the no-positive-pressure rule by holding a
DC vacuum with the solenoids (say −30 mmHg) and superimposing an AC swing
(say ±15 mmHg), so the cup never rises above atmosphere. Silent, no wear,
any waveform, hundreds of Hz. Rejected for now on amplitude: roughly
±4 mmHg in 30 cm³ for a ±0.5 mm excursion on a 20 mm diaphragm, versus
about ±24 mmHg in 5 cm³. It needs a much smaller chamber than the insert
has. **Kept as the fallback** if the chopper's amplitude disappoints.

**3. Fast industrial valves** — Festo MHJ10, rated 1000 Hz, 2–3 ms.
Rejected on cost and orifice size: roughly $100–200 each, two needed, and
less flow than the current valves.

**4. Rotary chopper disc — CHOSEN.** No switching time, frequency set by
motor speed, uses the tank's stored energy so amplitude stays large, and
it is mostly a printed part plus a motor. Fits the stated architecture
exactly: vacuum and vent, correctly timed.

---

## The design

### Topology

    TANK ──► SOL4 ──► [chopper disc] ──► CUP PLENUM ──► insert
                                             │
                                             ├─► bleed orifice ──► atmosphere
                                             └─► SOL5 ──► atmosphere

One rotating part. The disc chops the tank connection; a **fixed bleed
orifice** provides the return stroke. There is no second set of ports to
time against the first — that is what keeps it printable.

- Hole aligned → cup pulled toward tank vacuum.
- Hole past → bleed drags it back toward atmosphere.

Mean pressure is set by the ratio of chopper flow to bleed flow. Amplitude
is set by hole size and speed. Both are tuned by swapping printed parts.

### Frequency

    frequency = holes × RPM ÷ 60

       6 holes ×  1,000 RPM =  100 Hz
       6 holes ×  3,000 RPM =  300 Hz
       6 holes × 10,000 RPM = 1000 Hz

### Starting geometry

| | |
|---|---|
| Disc diameter | 40 mm |
| Holes | 6 × Ø3 mm |
| Hole circle radius | 14 mm |
| Bleed orifices | a set: Ø0.5, 0.8, 1.2, 1.6 mm, interchangeable |

Seal on the periphery, after US 4,881,574 — the disc's outer edge stays
continuous and the holes sit inboard of it. A thin PTFE washer or a
flat-lapped face between disc and port plate.

### Safety

The chopper **adds to** the existing path and replaces nothing.

- **SOL4** stays the master, upstream of the chopper. Loses power → vacuum
  is cut off.
- **SOL5** stays the vent on the cup plenum. Loses power → opens to
  atmosphere.
- The chopper may coast to rest wherever it likes; its position cannot
  hold vacuum on a body, because SOL4 is shut and SOL5 is open.

The disc spins fast enough to need a guard and a balanced print.

### The hose is part of the circuit

At these frequencies the hose stops being plumbing and becomes a resonator:

    quarter-wave resonance = 343 m/s ÷ (4 × length)

    0.5 m → 171 Hz        1.0 m → 86 Hz

That is inside the target band. It will amplify some frequencies and cancel
others, and will read as "this toy has a sweet spot" when it is the hose.
Keep the hose short and fixed, and **record its length with every
measurement**. (The Novoluto patent mentions a 0.5 m connecting element;
they are not unaware of this.)

---

## What gets built first

A bench rig, not a feature. In order:

1. Print the disc, plenum, port plate and motor mount.
2. A standalone Go program: drive the motor, log **raw ADC counts** against
   time to CSV. Raw, not calibrated — a rig that characterises the safety
   code must not import it.
3. Sweep speed. Plot pressure swing against frequency.

That answers the three things arithmetic cannot: whether amplitude survives
at speed, where the hose resonance actually sits, and what the tank costs
per second at rate.

Only then is there anything worth designing into the harness.

---

## Left to the builder

- Motor choice — see the open decision below.
- Plenum volume: keep it as small as the fittings allow; every cm³ costs
  amplitude.
- Bearing and shaft: the 1988 patent used roller bearings and packing; a
  printed version can probably use a press-fit 608 and live with leakage,
  since leakage to atmosphere on the plenum side is a bleed, not a hazard.
- Whether the disc chops between tank and plenum, or between plenum and
  atmosphere. The design above chops the tank side. The other way round is
  worth a print.

## Settled: brushed DC on PWM, and the sensor is the tachometer

Morris chose a brushed DC motor on a PWM pin, reusing the pump-control
pattern, and tuning by hand to find the setup. The objection to that was
that commanded duty is not actual RPM, so pressure would be plotted
against a guess.

That objection dissolves: **the pressure sensor already measures the
delivered frequency.** The chopper's rate is the dominant frequency in the
pressure trace. Count the peaks, or FFT it, and the number falls out — and
it is a better number than a tachometer could give, because it includes
whatever the hose did to the pulse on the way. A motor tacho would only
ever report what the disc did, not what reached her.

So: no encoder, no hall sensor. Log pressure, read frequency off the trace.

### But the rig must sample fast enough to see it

    SPI clock           1 MHz
    MCP3008 conversion  24 clocks = 24 us
    theoretical rate    42 kSPS
    with Go overhead    ~4 kSPS
    Nyquist ceiling     ~2000 Hz observable

Plenty — but only from a tight loop. Nothing in the existing harness
samples anywhere near that: the e-stop ticks at 500 ms, the button at
20 ms, the message bus at 100 Hz. All of them are far below the band and
would alias the pulse into nonsense.

The rig needs its own sampling loop at a few kHz, writing raw counts with
timestamps and nothing else in the hot path.

### THE 50 Hz PWM TRAP — read this before wiring anything

`hardware/gpio/sysfspwm.go`:

    // 20ms (50 Hz) is a conservative starting point for a DC pump
    const DefaultPWMPeriod = 20 * time.Millisecond

**That carrier sits inside the target band.** Drive the chopper motor from
that default and the motor gets 50 Hz torque pulses, which will show up in
the pressure trace as a strong 50 Hz component — indistinguishable, by
eye, from the chopper doing something interesting at 50 Hz. It would read
as a sweet spot. It is the PWM.

The chopper motor's PWM must run **well above the measurement band —
20 kHz is the usual choice**, and is inaudible as a bonus. That is not the
sysfs default and must be set explicitly.

The L293D also belongs to the pump; it is a 600 mA lossy part and a poor
fit for a motor spun continuously at speed. The chopper wants its own
driver — a small MOSFET module or a DRV8871-class part that is happy at
20 kHz.

## Open decision

None blocking. The motor question is settled above.

Still to decide when there is hardware in front of you: plenum volume,
bearing choice, and whether the disc chops the tank side or the
atmosphere side.

Whether this repo goes to GitHub, and public or private, is unanswered
and nothing has been pushed.
