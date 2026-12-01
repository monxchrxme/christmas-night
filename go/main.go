package main

import (
	"encoding/csv"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strconv"
	"time"
)

type Sample struct {
	Frame                                 int
	Elapsed, FrameMS, RenderMS, PresentMS float64
}

func summarize(v []float64) map[string]any {
	a := append([]float64(nil), v...)
	sort.Float64s(a)
	quantile := func(q float64) float64 { return a[int(math.Round(float64(len(a)-1)*q))] }
	over33, over50 := 0, 0
	for _, x := range a {
		if x > 1000.0/30 {
			over33++
		}
		if x > 50 {
			over50++
		}
	}
	return map[string]any{"median_ms": quantile(.5), "p95_ms": quantile(.95), "p99_ms": quantile(.99), "max_ms": a[len(a)-1], "over_33ms": over33, "over_50ms": over50}
}
func exportImage(frame *Image, w, h int) *Image {
	if w == W && h == H {
		return frame
	}
	scale := math.Min(float64(w)/W, float64(h)/H)
	ww, hh := int(math.Round(W*scale)), int(math.Round(H*scale))
	out := NewImage(w, h)
	out.Fill(Color{2, 5, 11})
	out.Blit(frame.Resized(ww, hh), (w-ww)/2, (h-hh)/2, 255, false)
	return out
}
func writeTrace(path string, samples []Sample) error {
	if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
		return err
	}
	f, err := os.Create(path)
	if err != nil {
		return err
	}
	defer f.Close()
	w := csv.NewWriter(f)
	defer w.Flush()
	if err = w.Write([]string{"frame", "elapsed_s", "frame_ms", "render_ms", "present_ms"}); err != nil {
		return err
	}
	for _, s := range samples {
		if err = w.Write([]string{strconv.Itoa(s.Frame), strconv.FormatFloat(s.Elapsed, 'f', 9, 64), strconv.FormatFloat(s.FrameMS, 'f', 6, 64), strconv.FormatFloat(s.RenderMS, 'f', 6, 64), strconv.FormatFloat(s.PresentMS, 'f', 6, 64)}); err != nil {
			return err
		}
	}
	return w.Error()
}
func run() error {
	o, err := ParseOptions(os.Args[1:])
	if errors.Is(err, flag.ErrHelp) {
		fmt.Print(helpText)
		return nil
	}
	if err != nil {
		return err
	}
	var native *Native
	if !o.Headless {
		native, err = OpenNative(o)
		if err != nil {
			return err
		}
		defer native.Close()
	}
	assets, err := LoadAssets()
	if err != nil {
		return err
	}
	scene := NewScene(o.Seed, o.Reduced)
	scene.SetSnow(math.Round(o.Snow*4) / 4)
	scene.FireworkLevel = o.Fireworks
	frame := NewImage(W, H)
	help := assets.Panel("SPACE pause / click burst / A auto / [] bursts / +/- snow / Ctrl/Cmd +/- size / Ctrl/Cmd 0 reset / F full / R replay / H help / ESC")
	pause := assets.Panel("PAUSED / SPACE resume / A auto fireworks / H help / ESC exit")
	var status *Image
	var statusUntil time.Time
	paused, showHelp := false, false
	samples := make([]Sample, 0, max(1, int(o.Benchmark*600)+100))
	start := time.Now()
	previous, deadline := start, start
	target := time.Duration(0)
	if o.FPS > 0 {
		target = time.Duration(float64(time.Second) / o.FPS)
	}
	count := 0
	traceElapsed := 0.0
loop:
	for {
		if o.Frames == 0 && target > 0 {
			deadline = deadline.Add(target)
			now := time.Now()
			if deadline.After(now) {
				time.Sleep(deadline.Sub(now))
			} else if now.Sub(deadline) > target {
				deadline = now
			}
		}
		now := time.Now()
		elapsed := now.Sub(previous).Seconds()
		previous = now
		dt := math.Min(elapsed, .1)
		if o.Frames > 0 {
			dt = 1.0 / 60
		}
		renderStart := time.Now()
		if native != nil {
			for {
				e, ok := native.Poll()
				if !ok {
					break
				}
				if e.Type == EvQuit {
					break loop
				}
				message := ""
				if e.Type == EvKey {
					if e.Repeat != 0 && (e.Key == KeyA || e.Key == KeyH || e.Key == KeyF || e.Key == KeyR) {
						continue
					}
					if o.BenchmarkLock && e.Key != KeyEscape {
						continue
					}
					switch {
					case e.Key == KeyEscape:
						break loop
					case e.Modifier != 0 && (e.Key == KeyPlus || e.Key == KeyMinus || e.Key == KeyZero):
						factor := 1.15
						if e.Key == KeyMinus {
							factor = 1 / 1.15
						}
						if err = native.Resize(factor, e.Key == KeyZero); err != nil {
							return err
						}
						size := native.Size()
						message = fmt.Sprintf("WINDOW %d x %d / Ctrl/Cmd +/- size / Ctrl/Cmd 0 reset", size[0], size[1])
					case e.Key == KeySpace:
						paused = !paused
					case e.Key == KeyH:
						showHelp = !showHelp
					case e.Key == KeyR:
						scene.Restart()
					case e.Key == KeyA:
						scene.ToggleAuto()
						state := "OFF"
						if scene.AutoFireworks {
							state = "ON"
						}
						message = "A / AUTO FIREWORKS " + state + " / click to launch"
					case e.Key == KeyF:
						if err = native.Fullscreen(); err != nil {
							return err
						}
					case e.Key == KeyPlus:
						scene.SetSnow(scene.SnowLevel + .25)
						message = fmt.Sprintf("SNOW %d/10 / +/- change / larger flakes at high levels", int(scene.SnowLevel*4))
					case e.Key == KeyMinus:
						scene.SetSnow(scene.SnowLevel - .25)
						message = fmt.Sprintf("SNOW %d/10 / +/- change / larger flakes at high levels", int(scene.SnowLevel*4))
					case e.Key == KeyLeft || e.Key == KeyRight:
						delta := -1
						if e.Key == KeyRight {
							delta = 1
						}
						scene.ChangeFireworks(delta)
						message = fmt.Sprintf("FIREWORKS %d/5 / [ less / ] more / A auto", scene.FireworkLevel)
					}
				} else if e.Type == EvClick && !paused && !o.BenchmarkLock {
					if pos, ok := native.ScenePoint(e.X, e.Y); ok {
						scene.Burst(&pos, false)
					}
				}
				if message != "" {
					status = assets.Panel(message)
					statusUntil = time.Now().Add(2500 * time.Millisecond)
				}
			}
		}
		if !paused {
			scene.Update(dt)
		}
		scene.Draw(frame, assets)
		var overlay *Image
		if paused {
			overlay = pause
		} else if showHelp {
			overlay = help
		} else if time.Now().Before(statusUntil) {
			overlay = status
		}
		if overlay != nil {
			frame.Blit(overlay, (W-overlay.W)/2, H-48, 235, false)
		}
		presentStart := time.Now()
		if native != nil {
			if err = native.Present(frame); err != nil {
				return err
			}
		}
		count++
		if o.Benchmark > 0 {
			traceElapsed += elapsed
			samples = append(samples, Sample{Frame: count - 1, Elapsed: traceElapsed, FrameMS: elapsed * 1000, RenderMS: presentStart.Sub(renderStart).Seconds() * 1000, PresentMS: time.Since(presentStart).Seconds() * 1000})
		}
		if (o.Frames > 0 && uint64(count) >= o.Frames) || (o.Benchmark > 0 && time.Since(start).Seconds() >= o.Benchmark) {
			break
		}
	}
	seconds := time.Since(start).Seconds()
	if o.Screenshot != "" {
		w, h := o.Width, o.Height
		if native != nil {
			size := native.Size()
			w, h = size[0], size[1]
		}
		if err = exportImage(frame, w, h).Save(o.Screenshot); err != nil {
			return err
		}
		fmt.Println("Сохранено:", o.Screenshot)
	}
	if o.Benchmark > 0 && len(samples) > 0 {
		frames, renders, presents := make([]float64, len(samples)), make([]float64, len(samples)), make([]float64, len(samples))
		for i, s := range samples {
			frames[i], renders[i], presents[i] = s.FrameMS, s.RenderMS, s.PresentMS
		}
		var size, position any
		var display any
		backend := "headless"
		vsync := false
		if native != nil {
			size, position, display = native.Size(), native.Position(), native.Display()
			backend = native.Backend()
			vsync = native.VSync()
		}
		var fpsLimit any
		if o.FPS > 0 {
			fpsLimit = o.FPS
		}
		result := map[string]any{"edition": "go", "backend": backend, "seconds": seconds, "frames": count, "fps": float64(count) / seconds, "scene_size": [2]int{W, H}, "window_size": size, "window_position": position, "startup_display": display, "snow": scene.SnowLevel, "firework_level": scene.FireworkLevel, "fps_limit": fpsLimit, "vsync": vsync, "sdl_version": SDLVersion(), "go_version": runtime.Version(), "frame": summarize(frames), "render": summarize(renders), "present": summarize(presents)}
		data, err := json.MarshalIndent(result, "", "  ")
		if err != nil {
			return err
		}
		fmt.Println(string(data))
	}
	if o.Trace != "" {
		if err = writeTrace(o.Trace, samples); err != nil {
			return err
		}
	}
	return nil
}
func init() { runtime.LockOSThread() }
func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, "Ошибка:", err)
		os.Exit(1)
	}
}
