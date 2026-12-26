package main

import (
	"bufio"
	"fmt"
	"os"
	"time"
)

// The sweep: hold a duty, sample as fast as the loop will go, write every
// sample. No averaging, no filtering, no calibration in the hot loop. The
// CSV is the raw record; everything interesting is an analysis step that
// can be redone without re-running the bench.

type sweepCfg struct {
	dutyMin, dutyMax, dutyStep float64
	dwell                      time.Duration
	settle                     time.Duration
	maxCount                   int
	out                        string
}

type stepStat struct {
	duty     float64
	n        int
	min, max int
	meanRate float64
}

// run returns the per-step summary, or an error. It is the caller's job to
// vent: run never leaves the plant armed on the way out, but it also never
// assumes it is the only thing that will try.
func run(p plant, c sweepCfg) ([]stepStat, error) {
	f, err := os.Create(c.out)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	w := bufio.NewWriterSize(f, 1<<20)
	defer w.Flush()

	fmt.Fprintf(w, "# %s\n", p.describe())
	fmt.Fprintf(w, "# raw ADC counts, 0..%d. NOT calibrated, NOT mmHg.\n", adcMax)
	fmt.Fprintf(w, "# t_us is monotonic since the sweep started.\n")
	fmt.Fprintln(w, "t_us,duty,count")

	var stats []stepStat
	start := time.Now()

	for d := c.dutyMin; d <= c.dutyMax+1e-9; d += c.dutyStep {
		if err := p.setDuty(d); err != nil {
			return stats, fmt.Errorf("set duty %.3f: %w", d, err)
		}
		time.Sleep(c.settle)

		st := stepStat{duty: d, min: adcMax + 1, max: -1}
		deadline := time.Now().Add(c.dwell)
		t0 := time.Now()
		for time.Now().Before(deadline) {
			n, err := p.sample()
			if err != nil {
				return stats, fmt.Errorf("sample at duty %.3f: %w", d, err)
			}
			// THE ONLY THING THIS LOOP IS ALLOWED TO DECIDE. Over the
			// ceiling and the run stops; the caller vents. A raw count,
			// because converting here would mean trusting a calibration
			// the whole point of this rig is to establish.
			if n > c.maxCount {
				return stats, fmt.Errorf(
					"ABORT: %d counts at duty %.3f is over the ceiling of %d",
					n, d, c.maxCount)
			}
			fmt.Fprintf(w, "%d,%.4f,%d\n",
				time.Since(start).Microseconds(), d, n)
			st.n++
			if n < st.min {
				st.min = n
			}
			if n > st.max {
				st.max = n
			}
		}
		el := time.Since(t0).Seconds()
		if el > 0 {
			st.meanRate = float64(st.n) / el
		}
		stats = append(stats, st)
		fmt.Printf("  duty %.2f   n=%-7d  %5.0f S/s   counts %d..%d  (span %d)\n",
			st.duty, st.n, st.meanRate, st.min, st.max, st.max-st.min)
	}
	return stats, nil
}
