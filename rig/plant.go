package main

import (
	"fmt"
	"math"
	"math/rand"
	"time"

	"github.com/warthog618/go-gpiocdev"
)

// A plant is the thing being measured. Two of them: the real bench, and a
// synthetic one so the sweep, the CSV and the analysis can be exercised
// end to end on a machine with no Pi attached. The fake is for testing THIS
// PROGRAM. It is not a model of the valve and its numbers mean nothing.

type plant interface {
	setDuty(d float64) error
	sample() (int, error) // raw ADC counts, 0..1023
	vent() error          // motor off, tank shut, cup open to air
	arm() error           // tank open, vent shut
	describe() string
}

// ---------------------------------------------------------------- the bench

// Pin map, from the harness's own wiring. SOL4 is the insert's vacuum feed
// and SOL5 its vent; the chopper sits downstream of both, so during a run
// SOL4 stays OPEN and SOL5 stays SHUT and the disc does every alternation.
// That is the point of the rotary valve: the solenoids do not switch at all.
const (
	pinSOL4 = 23 // insert vacuum
	pinSOL5 = 24 // insert vent
	pinPump = 25 // pump enable
)

type bench struct {
	adc        *adc
	pwm        *pwm
	sol4, sol5 *gpiocdev.Line
	pump       *gpiocdev.Line
	ch         int
}

func openBench(dev string, speed, ch, chip, channel, carrier int) (*bench, error) {
	a, err := openADC(dev, speed)
	if err != nil {
		return nil, err
	}
	p, err := openPWM(chip, channel, carrier)
	if err != nil {
		a.Close()
		return nil, err
	}
	b := &bench{adc: a, pwm: p, ch: ch}
	req := func(pin int) (*gpiocdev.Line, error) {
		return gpiocdev.RequestLine("gpiochip0", pin,
			gpiocdev.AsOutput(0), gpiocdev.WithConsumer("rotary-pulse-rig"))
	}
	if b.sol4, err = req(pinSOL4); err != nil {
		return nil, fmt.Errorf("SOL4 (BCM %d): %w", pinSOL4, err)
	}
	if b.sol5, err = req(pinSOL5); err != nil {
		return nil, fmt.Errorf("SOL5 (BCM %d): %w", pinSOL5, err)
	}
	if b.pump, err = req(pinPump); err != nil {
		return nil, fmt.Errorf("pump (BCM %d): %w", pinPump, err)
	}
	return b, nil
}

func (b *bench) setDuty(d float64) error { return b.pwm.setDuty(d) }
func (b *bench) sample() (int, error)    { return b.adc.read(b.ch) }

func (b *bench) arm() error {
	if err := b.sol5.SetValue(0); err != nil { // vent shut FIRST
		return err
	}
	if err := b.sol4.SetValue(1); err != nil { // then tank open
		return err
	}
	return b.pump.SetValue(1)
}

// vent runs every step even when one fails, and reports the first failure.
// A half-finished vent is the dangerous outcome, so there is no early return.
func (b *bench) vent() error {
	var first error
	keep := func(err error) {
		if err != nil && first == nil {
			first = err
		}
	}
	keep(b.pwm.off())        // motor first: stop making pulses
	keep(b.pump.SetValue(0)) // pump off
	keep(b.sol4.SetValue(0)) // tank shut
	keep(b.sol5.SetValue(1)) // cup open to atmosphere
	return first
}

func (b *bench) describe() string {
	return fmt.Sprintf("bench: adc ch%d, pwm carrier %d Hz, SOL4=%d SOL5=%d pump=%d",
		b.ch, b.pwm.carrierHz(), pinSOL4, pinSOL5, pinPump)
}

// ---------------------------------------------------------------- the fake

// fakePlant invents a pressure trace so the sweep, the CSV writer and the
// analysis can be run on a laptop. It is a FIRST-ORDER ROLLOFF AND NOTHING
// MORE: amplitude falls as the chopper outruns the plenum's ability to
// refill. Any corner frequency it reports is the one typed in below. It
// proves the pipeline works, never that the valve does.
type fakePlant struct {
	duty      float64
	t0        time.Time
	rng       *rand.Rand
	cornerHz  float64
	maxRPM    float64
	holes     int
	meanCount float64
	ampCount  float64
	// Pace the fake at the rate the real SPI loop manages. Without this it
	// free-runs at millions of samples a second, writes a quarter-gigabyte
	// CSV for a six-second sweep, and tests a loop that will never exist.
	interval time.Duration
	next     time.Time
}

func newFake(holes int, cornerHz, maxRPM, sps float64) *fakePlant {
	iv := time.Duration(0)
	if sps > 0 {
		iv = time.Duration(float64(time.Second) / sps)
	}
	return &fakePlant{
		t0: time.Now(), rng: rand.New(rand.NewSource(1)),
		cornerHz: cornerHz, maxRPM: maxRPM, holes: holes,
		meanCount: 420, ampCount: 180, interval: iv, next: time.Now(),
	}
}

func (f *fakePlant) setDuty(d float64) error { f.duty = d; return nil }
func (f *fakePlant) arm() error              { return nil }
func (f *fakePlant) vent() error             { f.duty = 0; return nil }

func (f *fakePlant) hz() float64 {
	return f.duty * f.maxRPM / 60.0 * float64(f.holes)
}

func (f *fakePlant) sample() (int, error) {
	if f.interval > 0 {
		if d := time.Until(f.next); d > 0 {
			time.Sleep(d)
		}
		f.next = f.next.Add(f.interval)
	}
	hz := f.hz()
	t := time.Since(f.t0).Seconds()
	amp := f.ampCount / math.Sqrt(1+(hz/f.cornerHz)*(hz/f.cornerHz))
	v := f.meanCount*f.duty + amp*math.Sin(2*math.Pi*hz*t) + f.rng.NormFloat64()*3
	if v < 0 {
		v = 0
	}
	if v > adcMax {
		v = adcMax
	}
	return int(v), nil
}

func (f *fakePlant) describe() string {
	sps := 0.0
	if f.interval > 0 {
		sps = float64(time.Second) / float64(f.interval)
	}
	return fmt.Sprintf("FAKE plant (no hardware): %d holes, invented corner %.0f Hz, "+
		"max %.0f RPM, paced at %.0f S/s. Numbers from this run are not measurements",
		f.holes, f.cornerHz, f.maxRPM, sps)
}
