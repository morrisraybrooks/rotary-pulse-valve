package main

import (
	"fmt"
	"os"
	"unsafe"

	"golang.org/x/sys/unix"
)

// MCP3008 over spidev, by ioctl.
//
// Deliberately NOT imported from the vacuum harness. This rig exists to
// characterise the valve the harness's safety limits are built on; if it
// read pressure through the harness's own calibration and clamps it would
// be measuring those, not the valve. It logs RAW COUNTS. Calibration is an
// analysis step, applied later, by hand, in full view.
//
// 10-bit, so 0..1023. Channel 2 is the insert on this machine.

const (
	defaultSPIDev   = "/dev/spidev0.0"
	defaultSPISpeed = 1000000 // 1 MHz: 24 clocks a conversion = 24 us
	adcMax          = 1023
)

type spiTransfer struct {
	txBuf       uint64
	rxBuf       uint64
	length      uint32
	speedHz     uint32
	delayUsecs  uint16
	bitsPerWord uint8
	csChange    uint8
	txNBits     uint8
	rxNBits     uint8
	pad         uint16
}

const (
	spiIOCMagic   = 'k'
	spiIOCWrMode  = 0x40016b01
	spiIOCWrBits  = 0x40016b03
	spiIOCWrSpeed = 0x40046b04
)

type adc struct {
	f       *os.File
	speedHz uint32
	tx      [3]byte
	rx      [3]byte
}

func openADC(dev string, speedHz int) (*adc, error) {
	f, err := os.OpenFile(dev, os.O_RDWR, 0)
	if err != nil {
		return nil, fmt.Errorf("open %s: %w", dev, err)
	}
	a := &adc{f: f, speedHz: uint32(speedHz)}
	mode := byte(0)
	if err := a.ioctl(spiIOCWrMode, unsafe.Pointer(&mode)); err != nil {
		f.Close()
		return nil, fmt.Errorf("set spi mode: %w", err)
	}
	bits := byte(8)
	if err := a.ioctl(spiIOCWrBits, unsafe.Pointer(&bits)); err != nil {
		f.Close()
		return nil, fmt.Errorf("set spi bits: %w", err)
	}
	sp := uint32(speedHz)
	if err := a.ioctl(spiIOCWrSpeed, unsafe.Pointer(&sp)); err != nil {
		f.Close()
		return nil, fmt.Errorf("set spi speed: %w", err)
	}
	return a, nil
}

func (a *adc) ioctl(req uint, arg unsafe.Pointer) error {
	_, _, errno := unix.Syscall(unix.SYS_IOCTL, a.f.Fd(), uintptr(req), uintptr(arg))
	if errno != 0 {
		return errno
	}
	return nil
}

// read returns a raw 0..1023 count for one channel.
func (a *adc) read(ch int) (int, error) {
	a.tx[0] = 0x01
	a.tx[1] = byte(8+ch) << 4
	a.tx[2] = 0x00
	msg := spiTransfer{
		txBuf:       uint64(uintptr(unsafe.Pointer(&a.tx[0]))),
		rxBuf:       uint64(uintptr(unsafe.Pointer(&a.rx[0]))),
		length:      3,
		speedHz:     a.speedHz,
		bitsPerWord: 8,
	}
	req := uint(0x40006b00 | (uint(unsafe.Sizeof(msg)) << 16) | 0)
	if err := a.ioctl(req, unsafe.Pointer(&msg)); err != nil {
		return 0, fmt.Errorf("spi transfer: %w", err)
	}
	return int(a.rx[1]&0x03)<<8 | int(a.rx[2]), nil
}

func (a *adc) Close() error { return a.f.Close() }
