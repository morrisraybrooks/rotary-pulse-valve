#!/usr/bin/env python3
"""Turn a raw sweep CSV into the curve that matters: pressure amplitude
against pulse frequency.

Stdlib only -- no numpy, so it runs on the Pi as shipped.

WHAT IT DOES. For each duty step it takes the samples, removes the mean, and
runs a Goertzel scan across candidate frequencies to find the strongest
periodic component. That frequency is the chopper's REAL rate, which is not
the one you get from multiplying duty by an assumed RPM: a brushed motor
under load does not obey that. The amplitude at that frequency, in raw ADC
counts, is how much pulse actually reached the cup.

WHAT IT REFUSES TO DO. It does not convert counts to mmHg. The calibration
belongs to the machine and the sensor, not to this analysis, and quietly
applying one would hide the thing being measured.

Usage:  ./analyse.py data/sweep-01.csv [--holes 6]
"""
import csv
import math
import sys


def goertzel(xs, freq, fs):
    """Amplitude of one frequency, in the units of xs."""
    n = len(xs)
    if n < 4 or freq <= 0 or freq >= fs / 2:
        return 0.0
    k = 2.0 * math.cos(2.0 * math.pi * freq / fs)
    s1 = s2 = 0.0
    for x in xs:
        s0 = x + k * s1 - s2
        s2, s1 = s1, s0
    real = s1 - s2 * math.cos(2.0 * math.pi * freq / fs)
    imag = s2 * math.sin(2.0 * math.pi * freq / fs)
    return 2.0 * math.hypot(real, imag) / n


def fft(xs):
    """Iterative radix-2 FFT. Stdlib only, so no numpy on the Pi.

    THIS REPLACED A COARSE GOERTZEL SCAN THAT DID NOT WORK. The scan
    stepped in 7.5 Hz increments while a Goertzel bin over 8000 samples is
    about 0.5 Hz wide, so it walked straight over every peak it was
    looking for and reported whatever noise it happened to land on. On the
    synthetic sweep it got 645 Hz for a 300 Hz tone and called the
    amplitude 17 counts when peak-to-peak was 204. Caught only because the
    fake plant's true frequency was known. A scan grid must never be
    coarser than the resolution of the thing being scanned.
    """
    n = len(xs)
    if n & (n - 1):
        raise ValueError("fft needs a power-of-two length")
    # bit-reversal permutation
    out = [complex(x, 0.0) for x in xs]
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            out[i], out[j] = out[j], out[i]
    size = 2
    while size <= n:
        ang = -2.0 * math.pi / size
        wl = complex(math.cos(ang), math.sin(ang))
        for start in range(0, n, size):
            w = complex(1.0, 0.0)
            half = size // 2
            for k in range(start, start + half):
                u = out[k]
                v = out[k + half] * w
                out[k] = u + v
                out[k + half] = u - v
                w *= wl
        size <<= 1
    return out


def coarse_peak(xs, fs):
    """Frequency of the strongest component, to within one FFT bin."""
    n = 1
    while n * 2 <= len(xs):
        n *= 2
    if n < 64:
        return None
    seg = xs[:n]
    # Hann, to stop a tone between bins smearing across the whole spectrum.
    win = [x * 0.5 * (1.0 - math.cos(2.0 * math.pi * i / (n - 1)))
           for i, x in enumerate(seg)]
    spec = fft(win)
    best_k, best_m = 0, -1.0
    for k in range(1, n // 2):
        m = abs(spec[k])
        if m > best_m:
            best_k, best_m = k, m
    return best_k * fs / n, fs / n


def load(path):
    steps = {}
    with open(path) as f:
        rows = csv.reader(r for r in f if not r.startswith("#"))
        header = next(rows)
        ti, di, ci = (header.index(x) for x in ("t_us", "duty", "count"))
        for r in rows:
            if not r:
                continue
            steps.setdefault(float(r[di]), []).append(
                (int(r[ti]), int(r[ci])))
    return steps


def analyse_step(samples, fmin=2.0, fmax=None):
    ts = [t for t, _ in samples]
    xs = [float(c) for _, c in samples]
    n = len(xs)
    span = (ts[-1] - ts[0]) / 1e6
    if span <= 0 or n < 16:
        return None
    fs = (n - 1) / span
    nyq = fs / 2.0
    if fmax is None:
        fmax = nyq * 0.9
    fmax = min(fmax, nyq * 0.9)
    # SAMPLE TIMING JITTER IS A SILENT CORRUPTER. Every step of this
    # analysis treats the samples as evenly spaced. They are not: the loop
    # is paced by the SPI transfer and the scheduler. When the spread in
    # inter-sample gaps approaches the period of the signal, the tone
    # smears and the peak lands somewhere else entirely -- which is exactly
    # what happened to the top step of the first synthetic sweep, reported
    # as 341 Hz when the truth was 600. Measure it and say so.
    gaps = [ts[i + 1] - ts[i] for i in range(n - 1)]
    gmean = sum(gaps) / len(gaps)
    gsd = math.sqrt(sum((g - gmean) ** 2 for g in gaps) / len(gaps))

    mean = sum(xs) / n
    xs = [x - mean for x in xs]

    # FFT first to find the right bin, Goertzel after to pin the frequency
    # and read a true amplitude off the UNWINDOWED samples (the Hann window
    # halves coherent gain, so its magnitudes are not amplitudes).
    cp = coarse_peak(xs, fs)
    if cp is None:
        return None
    best_f, binw = cp
    if not (fmin <= best_f <= fmax):
        return dict(n=n, fs=fs, nyquist=nyq, mean=mean, peak_hz=best_f,
                    amp_counts=0.0, p2p=max(xs) - min(xs), out_of_band=True,
                    jitter_us=gsd, jitter_frac=0.0)
    best_a = goertzel(xs, best_f, fs)
    lo, hi = max(fmin, best_f - binw), min(fmax, best_f + binw)
    for _ in range(4):
        fine = (hi - lo) / 12.0
        if fine <= 0:
            break
        f = lo
        while f <= hi:
            a = goertzel(xs, f, fs)
            if a > best_a:
                best_f, best_a = f, a
            f += fine
        lo, hi = max(fmin, best_f - fine), min(fmax, best_f + fine)
    return dict(n=n, fs=fs, nyquist=nyq, mean=mean,
                peak_hz=best_f, amp_counts=best_a,
                p2p=max(xs) - min(xs), out_of_band=False,
                jitter_us=gsd,
                # How much of the detected period one standard deviation of
                # timing jitter eats. Past ~15% the frequency is a guess.
                jitter_frac=(gsd * 1e-6 * best_f if best_f > 0 else 0.0))


def selftest():
    """Feed the analysis tones it already knows the answer to.

    Perfectly uniform sample times and exact amplitudes, so a failure here
    is the analysis and nothing else. This exists because the first version
    of analyse_step reported 645 Hz for a 300 Hz tone and nobody would have
    known: the bench data it was written for has no right answer to check
    against. Any change to the scan must leave this passing.
    """
    fs = 4000.0
    cases = [(5.0, 50.0), (60.0, 110.0), (300.0, 52.0), (600.0, 52.0),
             (900.0, 30.0), (1500.0, 20.0)]
    print(f"  analysis selftest: {len(cases)} tones, fs={fs:.0f}, "
          f"uniform sample times\n")
    print("   true Hz   true amp     got Hz    got amp   f err%   a err%   ")
    print("   -------   --------     ------    -------   ------   ------   ")
    bad = 0
    for f0, a0 in cases:
        n = 8000
        samples = [(int(i / fs * 1e6),
                    int(500 + a0 * math.sin(2 * math.pi * f0 * i / fs)))
                   for i in range(n)]
        r = analyse_step(samples)
        if r is None:
            print(f"   {f0:7.1f}   {a0:8.1f}      FAILED TO ANALYSE")
            bad += 1
            continue
        fe = abs(r["peak_hz"] - f0) / f0 * 100
        ae = abs(r["amp_counts"] - a0) / a0 * 100
        ok = fe < 1.0 and ae < 10.0
        if not ok:
            bad += 1
        print(f"   {f0:7.1f}   {a0:8.1f}   {r['peak_hz']:8.1f}   "
              f"{r['amp_counts']:8.1f}   {fe:6.2f}   {ae:6.2f}   "
              f"{'ok' if ok else 'FAIL'}")
    print(f"\n  {len(cases)-bad}/{len(cases)} tones recovered "
          f"(frequency within 1%, amplitude within 10%)")
    return 1 if bad else 0


def main(argv):
    if len(argv) > 1 and argv[1] == "--selftest":
        return selftest()
    if len(argv) < 2:
        print(__doc__)
        return 2
    path = argv[1]
    holes = 6
    if "--holes" in argv:
        holes = int(argv[argv.index("--holes") + 1])

    steps = load(path)
    if not steps:
        print(f"no samples in {path}")
        return 1

    print(f"\n{path}")
    print("RAW ADC COUNTS. Not mmHg. Calibration is deliberately not applied.\n")
    print("  duty   samp/s   nyquist    peak Hz   amp(cts)   p2p   est RPM   jitter")
    print("  ----   ------   -------    -------   --------   ---   -------   ------")
    rows = []
    for duty in sorted(steps):
        r = analyse_step(steps[duty])
        if r is None:
            print(f"  {duty:.2f}   too few samples")
            continue
        rpm = r["peak_hz"] / holes * 60.0
        rows.append((duty, r, rpm))
        jf = r["jitter_frac"]
        flag = "  ok" if jf < 0.15 else "SUSPECT"
        print(f"  {duty:.2f}   {r['fs']:6.0f}   {r['nyquist']:7.0f}   "
              f"{r['peak_hz']:7.1f}   {r['amp_counts']:8.1f}   "
              f"{r['p2p']:3.0f}   {rpm:7.0f}   {jf*100:4.0f}% {flag}")

    if not rows:
        return 1

    shaky = [r for r in rows if r[1]["jitter_frac"] >= 0.15]
    if shaky:
        print(f"\n  {len(shaky)} step(s) marked SUSPECT: timing jitter is over 15% of")
        print("  the detected period, so those frequencies are not trustworthy.")
        print("  Sample faster, or accept a lower ceiling on the usable band.")

    # Only sound steps get to set the headline numbers.
    rows = [r for r in rows if r[1]["jitter_frac"] < 0.15] or rows
    peak = max(rows, key=lambda r: r[1]["amp_counts"])
    print(f"\n  strongest pulse: duty {peak[0]:.2f}, "
          f"{peak[1]['peak_hz']:.1f} Hz, {peak[1]['amp_counts']:.1f} counts")

    # Where amplitude has fallen to 1/sqrt(2) of its best: the -3 dB corner,
    # which is the honest answer to "how fast can this valve go".
    target = peak[1]["amp_counts"] / math.sqrt(2.0)
    corner = None
    for duty, r, _ in rows:
        if r["peak_hz"] > peak[1]["peak_hz"] and r["amp_counts"] < target:
            corner = r["peak_hz"]
            break
    if corner:
        print(f"  -3 dB corner:    about {corner:.0f} Hz -- above this the "
              f"valve is still turning but the cup stops feeling it")
    else:
        print("  -3 dB corner:    NOT REACHED in this sweep. Either the valve "
              "outruns the range tested, or the motor never got fast enough.")

    worst = min(r[1]["nyquist"] for r in rows)
    if any(r[1]["peak_hz"] > worst * 0.4 for r in rows):
        print(f"\n  WARNING: a peak sits above 40% of Nyquist ({worst:.0f} Hz). "
              "Aliasing is possible; shorten the dwell or speed up sampling "
              "before trusting the top of this range.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
