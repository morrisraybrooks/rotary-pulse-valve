package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"time"
)

// Hardware PWM through sysfs.
//
// THE CARRIER FREQUENCY IS THE WHOLE POINT OF THIS FILE. The harness drives
// its pump at 50 Hz (hardware/gpio/sysfspwm.go, DefaultPWMPeriod = 20ms),
// which is a sensible choice for a pump and a trap here: 50 Hz sits inside
// the band this rig is trying to measure, so the carrier would show up in
// the pressure trace as a peak that looks like a resonance and is not one.
//
// Default here is 20 kHz, two decades above anything we care about.
//
// PWM0 is GPIO 12/18 and the harness pump owns it. PWM1 is GPIO 13/19 and
// is free. Needs dtoverlay=pwm-2chan in /boot/firmware/config.txt.

const defaultPWMHz = 20000

type pwm struct {
	dir      string
	periodNS int
	exported bool
}

func openPWM(chip, channel, carrierHz int) (*pwm, error) {
	if carrierHz < 5000 {
		return nil, fmt.Errorf(
			"carrier %d Hz is too low: it lands in or near the band being "+
				"measured and will read as a resonance that is not there. "+
				"Use >= 5000 (default %d)", carrierHz, defaultPWMHz)
	}
	base := fmt.Sprintf("/sys/class/pwm/pwmchip%d", chip)
	dir := filepath.Join(base, fmt.Sprintf("pwm%d", channel))
	p := &pwm{dir: dir, periodNS: 1000000000 / carrierHz}

	if _, err := os.Stat(dir); os.IsNotExist(err) {
		if err := write(filepath.Join(base, "export"), strconv.Itoa(channel)); err != nil {
			return nil, fmt.Errorf("export pwm%d: %w (is dtoverlay=pwm-2chan set?)", channel, err)
		}
		p.exported = true
		// udev needs a moment to chmod the new directory.
		for i := 0; i < 50; i++ {
			if _, err := os.Stat(filepath.Join(dir, "period")); err == nil {
				break
			}
			time.Sleep(10 * time.Millisecond)
		}
	}
	// Duty must go to zero before the period changes, or the kernel rejects
	// a duty that is longer than the new period.
	_ = write(filepath.Join(dir, "duty_cycle"), "0")
	if err := write(filepath.Join(dir, "period"), strconv.Itoa(p.periodNS)); err != nil {
		return nil, fmt.Errorf("set period: %w", err)
	}
	if err := write(filepath.Join(dir, "enable"), "1"); err != nil {
		return nil, fmt.Errorf("enable: %w", err)
	}
	return p, nil
}

// setDuty takes 0..1.
func (p *pwm) setDuty(d float64) error {
	if d < 0 {
		d = 0
	}
	if d > 1 {
		d = 1
	}
	return write(filepath.Join(p.dir, "duty_cycle"),
		strconv.Itoa(int(d*float64(p.periodNS))))
}

func (p *pwm) carrierHz() int { return 1000000000 / p.periodNS }

// off stops the motor. Called from the vent path, so it reports but never
// returns early: every later step still runs.
func (p *pwm) off() error {
	e1 := write(filepath.Join(p.dir, "duty_cycle"), "0")
	e2 := write(filepath.Join(p.dir, "enable"), "0")
	if e1 != nil {
		return e1
	}
	return e2
}

func write(path, val string) error { return os.WriteFile(path, []byte(val), 0o644) }
