package main

import (
	"flag"
	"fmt"
	"io"
	"math"
	"strconv"
	"strings"
)

type Options struct {
	Width, Height                                          int
	Seed                                                   uint64
	Fullscreen, Reduced, Headless, Software, BenchmarkLock bool
	Frames                                                 uint64
	Benchmark, FPS, Snow                                   float64
	Fireworks, Display                                     int
	Screenshot, Trace                                      string
}

func ParseOptions(args []string) (*Options, error) {
	o := &Options{}
	f := flag.NewFlagSet("winter-night-go", flag.ContinueOnError)
	f.SetOutput(io.Discard)
	size := f.String("size", "1280x960", "window size WIDTHxHEIGHT")
	f.Uint64Var(&o.Seed, "seed", 12, "deterministic seed")
	f.BoolVar(&o.Fullscreen, "fullscreen", false, "fullscreen")
	f.BoolVar(&o.Reduced, "reduced-motion", false, "calm mode")
	f.BoolVar(&o.Headless, "headless", false, "render without a window")
	f.BoolVar(&o.Software, "software", false, "SDL software output")
	f.BoolVar(&o.BenchmarkLock, "benchmark-lock", false, "lock controls during timing")
	f.Uint64Var(&o.Frames, "frames", 0, "stop after N fixed 1/60 second steps")
	f.Float64Var(&o.Benchmark, "benchmark", 0, "stop after N real seconds")
	f.Float64Var(&o.FPS, "fps", 0, "optional limit; default uncapped and no VSync")
	f.Float64Var(&o.Snow, "snow", 1, "snow density 0..2.5")
	f.IntVar(&o.Fireworks, "fireworks", 2, "firework intensity 1..5")
	f.IntVar(&o.Display, "display", -1, "monitor index; default follows launching terminal")
	f.StringVar(&o.Screenshot, "screenshot", "", "write PNG")
	f.StringVar(&o.Trace, "trace", "", "write frame timing CSV, requires --benchmark")
	if err := f.Parse(args); err != nil {
		return nil, err
	}
	if f.NArg() != 0 {
		return nil, fmt.Errorf("unexpected argument: %s", f.Arg(0))
	}
	parts := strings.Split(strings.ToLower(*size), "x")
	if len(parts) != 2 {
		return nil, fmt.Errorf("invalid --size")
	}
	var err error
	o.Width, err = strconv.Atoi(parts[0])
	if err != nil {
		return nil, fmt.Errorf("invalid --size")
	}
	o.Height, err = strconv.Atoi(parts[1])
	if err != nil || o.Width < 480 || o.Height < 320 || o.Width > 7680 || o.Height > 4320 {
		return nil, fmt.Errorf("--size must be from 480x320 through 7680x4320")
	}
	if math.IsNaN(o.Snow) || math.IsInf(o.Snow, 0) || o.Snow < 0 || o.Snow > 2.5 {
		return nil, fmt.Errorf("--snow must be 0..2.5")
	}
	if o.Fireworks < 1 || o.Fireworks > 5 {
		return nil, fmt.Errorf("--fireworks must be 1..5")
	}
	if o.Display < -1 {
		return nil, fmt.Errorf("invalid --display")
	}
	if math.IsNaN(o.Benchmark) || math.IsInf(o.Benchmark, 0) || o.Benchmark < 0 || math.IsNaN(o.FPS) || math.IsInf(o.FPS, 0) || o.FPS < 0 {
		return nil, fmt.Errorf("invalid time or FPS value")
	}
	explicit := map[string]bool{}
	f.Visit(func(x *flag.Flag) { explicit[x.Name] = true })
	if (explicit["benchmark"] && o.Benchmark == 0) || (explicit["fps"] && o.FPS == 0) || (explicit["frames"] && o.Frames == 0) {
		return nil, fmt.Errorf("time, FPS and frame limits must be positive")
	}
	if o.Trace != "" && o.Benchmark == 0 {
		return nil, fmt.Errorf("--trace requires --benchmark")
	}
	if o.Headless && o.Frames == 0 && o.Benchmark == 0 {
		o.Frames = 360
	}
	return o, nil
}

const helpText = `Winter Night — Go

Usage: winter-night [options]
--size WIDTHxHEIGHT  --fullscreen  --seed NUMBER
--snow 0..2.5  --fireworks 1..5  --reduced-motion
--headless  --frames NUMBER  --screenshot FILE
--benchmark SECONDS  --trace CSV  --benchmark-lock
--software  --display NUMBER  --fps NUMBER (default uncapped)

A auto fireworks; [] intensity; click burst; +/- snow;
Ctrl/Cmd +/- window size; Ctrl/Cmd 0 reset; F fullscreen;
R replay; SPACE pause; H help; ESC exit.
`
