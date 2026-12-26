// Command rig characterises the rotary chopper valve on the bench.
//
// WHAT IT IS FOR. Every pressure number in this repository so far is
// arithmetic: plenum volume from CAD, frequency from RPM times holes,
// amplitude from nothing at all. This program replaces the last one with a
// measurement. It spins the chopper across a range of motor duties, samples
// the insert pressure as fast as the SPI bus allows, and writes every raw
// count to a CSV. What comes out is pressure amplitude against pulse
// frequency: the curve that says where this valve stops working.
//
// WHAT IT IS NOT FOR. Nothing here goes on a body. It drives the insert
// circuit with no cup attached, or with a sealed test volume standing in for
// one. It imports nothing from the vacuum harness on purpose: a rig that
// measured through the harness's calibration and clamps would be measuring
// those instead of the valve.
//
// Usage on the Pi:
//
//	sudo ./rig -out data/sweep-01.csv
//	./rig -fake -out /tmp/fake.csv     # no hardware; exercises the pipeline
//
// The sweep ALWAYS ends vented: motor off, tank shut, cup open to air. That
// holds for a clean finish, an abort on the pressure ceiling, a Ctrl-C, and
// a panic.
package main

import (
	"flag"
	"fmt"
	"os"
	"os/signal"
	"syscall"
	"time"
)

func main() {
	var (
		fake     = flag.Bool("fake", false, "no hardware: synthetic plant, to exercise this program")
		dev      = flag.String("dev", defaultSPIDev, "spidev node")
		speed    = flag.Int("spi-hz", defaultSPISpeed, "SPI clock")
		ch       = flag.Int("adc-ch", 2, "MCP3008 channel (2 = insert)")
		pwmChip  = flag.Int("pwm-chip", 0, "pwmchip index")
		pwmCh    = flag.Int("pwm-ch", 1, "pwm channel (1 = GPIO 13/19; 0 is the harness pump)")
		carrier  = flag.Int("carrier-hz", defaultPWMHz, "motor PWM carrier")
		dutyMin  = flag.Float64("duty-min", 0.10, "first motor duty")
		dutyMax  = flag.Float64("duty-max", 1.00, "last motor duty")
		dutyStep = flag.Float64("duty-step", 0.05, "duty increment")
		dwell    = flag.Duration("dwell", 2*time.Second, "sampling time per step")
		settle   = flag.Duration("settle", 700*time.Millisecond, "wait after a duty change before sampling")
		maxCount = flag.Int("max-count", 900, "abort and vent above this raw count")
		out      = flag.String("out", "", "CSV path (required)")
		holes    = flag.Int("holes", 6, "chopper holes, for the fake plant and the report")
		maxRPM   = flag.Float64("max-rpm", 6000, "assumed RPM at full duty, for reporting Hz")
		fakeSPS  = flag.Float64("fake-sps", 4000, "sample rate the fake plant pretends to achieve")
	)
	flag.Parse()

	if *out == "" {
		fmt.Fprintln(os.Stderr, "-out is required: this program exists to produce a CSV")
		os.Exit(2)
	}
	if *maxCount < 1 || *maxCount > adcMax {
		fmt.Fprintf(os.Stderr, "-max-count must be 1..%d\n", adcMax)
		os.Exit(2)
	}

	var p plant
	var err error
	if *fake {
		p = newFake(*holes, 180, *maxRPM, *fakeSPS)
	} else {
		p, err = openBench(*dev, *speed, *ch, *pwmChip, *pwmCh, *carrier)
		if err != nil {
			fmt.Fprintf(os.Stderr, "open bench: %v\n", err)
			os.Exit(1)
		}
	}

	// THE VENT PATH. Three ways out of this program and all of them pass
	// through here: normal return, panic, and signal. A rig that leaves the
	// tank connected because it crashed is the failure that matters.
	vented := false
	ventOnce := func(why string) {
		if vented {
			return
		}
		vented = true
		if err := p.vent(); err != nil {
			fmt.Fprintf(os.Stderr, "VENT FAILED (%s): %v -- CHECK THE RIG BY HAND\n", why, err)
			return
		}
		fmt.Printf("vented (%s)\n", why)
	}
	defer ventOnce("exit")

	sig := make(chan os.Signal, 1)
	signal.Notify(sig, os.Interrupt, syscall.SIGTERM)
	go func() {
		s := <-sig
		ventOnce(s.String())
		os.Exit(130)
	}()

	fmt.Println(p.describe())
	fmt.Printf("ceiling %d counts; over that the sweep aborts and vents\n", *maxCount)
	if *fake {
		fmt.Println("FAKE RUN. Nothing below is a measurement.")
	}

	if err := p.arm(); err != nil {
		fmt.Fprintf(os.Stderr, "arm: %v\n", err)
		ventOnce("arm failed")
		os.Exit(1)
	}

	stats, runErr := run(p, sweepCfg{
		dutyMin: *dutyMin, dutyMax: *dutyMax, dutyStep: *dutyStep,
		dwell: *dwell, settle: *settle, maxCount: *maxCount, out: *out,
	})
	ventOnce("sweep done")

	report(stats, *holes, *maxRPM)
	if runErr != nil {
		fmt.Fprintf(os.Stderr, "\n%v\n", runErr)
		fmt.Fprintf(os.Stderr, "partial data kept in %s\n", *out)
		os.Exit(1)
	}
	fmt.Printf("\nwrote %s\n", *out)
}

func report(stats []stepStat, holes int, maxRPM float64) {
	if len(stats) == 0 {
		return
	}
	fmt.Println("\n  duty    est Hz    span (counts)   samples/s")
	fmt.Println("  ----    ------    -------------   ---------")
	for _, s := range stats {
		// est Hz assumes duty maps linearly to RPM. IT DOES NOT. Brushed DC
		// under load is nothing like linear, which is why the real frequency
		// comes out of the pressure trace in analyse.py and not from here.
		hz := s.duty * maxRPM / 60.0 * float64(holes)
		fmt.Printf("  %.2f   %7.1f   %13d   %9.0f\n",
			s.duty, hz, s.max-s.min, s.meanRate)
	}
	fmt.Println("\n  'est Hz' assumes duty is proportional to RPM, which for a brushed")
	fmt.Println("  motor under load it is not. The real frequency is whatever the")
	fmt.Println("  pressure trace says: run analyse.py on the CSV.")
}
