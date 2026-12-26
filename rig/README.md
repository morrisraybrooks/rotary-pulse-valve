# The bench rig

Every pressure number in this repository is arithmetic. Plenum volume came
from CAD, frequency from RPM times holes, amplitude from nothing at all.

This program replaces the last one with a measurement.

## What it produces

Pressure amplitude against pulse frequency: the curve that says where this
valve stops working. Raw ADC counts, never mmHg — calibration belongs to
the machine and the sensor, and applying one in the hot loop would hide the
thing being measured.

## Running it

    cd rig && go build -o rig .

    sudo ./rig -out ../data/sweep-01.csv      # on the Pi
    ./rig -fake -out /tmp/fake.csv            # anywhere; no hardware

    python3 analyse.py ../data/sweep-01.csv --holes 6
    python3 analyse.py --selftest             # checks the analysis itself

## Safety

The sweep always ends vented — motor off, tank shut, cup open to air — on a
clean finish, on a Ctrl-C, on a SIGTERM, and on an abort. `-max-count`
(default 900 of 1023) stops the run and vents if pressure climbs past it.

**Nothing here goes on a body.** It drives the insert circuit with no cup
attached, or with a sealed test volume standing in for one.

It imports nothing from the vacuum harness, on purpose. A rig that measured
through the harness's own calibration and clamps would be measuring those
instead of the valve.

## Two traps this code exists to avoid

**The 50 Hz carrier.** The harness drives its pump at 50 Hz
(`hardware/gpio/sysfspwm.go`, `DefaultPWMPeriod = 20ms`) — sensible for a
pump, and a trap here, because 50 Hz sits inside the band being measured and
would appear in the trace as a resonance that does not exist. This rig
defaults to 20 kHz and refuses anything under 5 kHz. It also uses PWM1
(GPIO 13/19); PWM0 belongs to the pump.

**Commanded duty is not RPM.** A brushed motor under load does not obey
that, so the real frequency comes out of the pressure trace, not out of the
duty setting. The `est Hz` column is labelled as the guess it is.

## Solenoids

Five, the same five already on the machine. The chopper adds a motor, not a
valve. During a sweep SOL4 stays open and SOL5 stays shut, and the disc does
every alternation — the solenoids do not switch at all.

## A warning the analysis prints for itself

`analyse.py` measures the spread of its own sample intervals and marks a
step SUSPECT when jitter exceeds 15% of the detected period. It is
deliberately conservative: a flagged step may still be right, but an
unflagged one is trustworthy. This exists because the first synthetic sweep
reported 341 Hz for a 600 Hz tone and nothing said so.

## Not tested on hardware

No Pi was attached when this was written. The SPI ioctl, the sysfs PWM path
and the gpiocdev line requests have never run against a real MCP3008, a real
motor or a real solenoid driver. Expect to debug those on the first run.

What is NOT a worry here: solenoid wiring polarity. A DC solenoid coil is
not polarity-sensitive — swap the two wires and it still energises and still
pulls the plunger. Whether de-energising vents or seals is decided by which
valve was bought (normally-closed or normally-open) and which port went
where, and on this machine that is long since settled by use.
