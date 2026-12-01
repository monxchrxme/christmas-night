package main

import (
	"math"
	"testing"
)

func TestAutoToggleManualBurst(t *testing.T) {
	s := NewScene(12, false)
	s.ToggleAuto()
	for i := 0; i < 600; i++ {
		s.Update(1.0 / 60)
	}
	for _, f := range s.Fireworks {
		if f.Active {
			t.Fatal("auto disabled but active burst")
		}
	}
	s.Burst(&[2]float64{200, 200}, false)
	active := 0
	for _, f := range s.Fireworks {
		if f.Active {
			active++
		}
	}
	if active != 1 {
		t.Fatal(active)
	}
	s.Update(5)
	s.ToggleAuto()
	s.Update(.01)
	active = 0
	for _, f := range s.Fireworks {
		if f.Active {
			active++
		}
	}
	if active != 1 {
		t.Fatal("auto did not restart")
	}
	s.ToggleAuto()
	active = 0
	for _, f := range s.Fireworks {
		if f.Active {
			active++
		}
	}
	if active != 1 {
		t.Fatal("off erased active burst")
	}
}
func TestLongSimulationBounded(t *testing.T) {
	s := NewScene(4, false)
	s.FireworkLevel = 5
	for i := 0; i < 7200; i++ {
		s.Update(1.0 / 60)
	}
	if len(s.Fireworks) != 12 {
		t.Fatal(len(s.Fireworks))
	}
	for _, f := range s.Snow {
		if f.X < -30 || f.X >= W+30 || f.Y < -15 || f.Y > H+15 {
			t.Fatalf("snow out of bounds: %+v", f)
		}
	}
}
func TestReplayPreservesPoolAndPreferences(t *testing.T) {
	s := NewScene(4, false)
	s.SetSnow(2.5)
	s.FireworkLevel = 5
	s.AutoFireworks = false
	ptr := &s.Fireworks[0]
	spark := &s.Fireworks[0].Sparks[0]
	s.Burst(nil, false)
	s.Restart()
	if ptr != &s.Fireworks[0] || spark != &s.Fireworks[0].Sparks[0] {
		t.Fatal("pool reallocated")
	}
	if s.SnowLevel != 2.5 || s.FireworkLevel != 5 || s.AutoFireworks || s.Time != 0 {
		t.Fatal("preferences changed")
	}
	for _, f := range s.Fireworks {
		if f.Active {
			t.Fatal("old firework survived restart")
		}
	}
}
func TestMotionDispersesAndFalls(t *testing.T) {
	a, ya := motion(.25)
	b, yb := motion(1.35)
	if b < a*2 || yb < ya+25 {
		t.Fatal(a, ya, b, yb)
	}
}
func TestReducedMotionAndGifts(t *testing.T) {
	s := NewScene(4, true)
	pos := s.Snow[0]
	s.Update(30)
	if pos != s.Snow[0] {
		t.Fatal("snow moved")
	}
	s.ToggleAuto()
	s.Update(.01)
	active := false
	for _, f := range s.Fireworks {
		active = active || f.Active
	}
	if !active {
		t.Fatal("manual activation failed")
	}
	if giftProgress(2, 0) != 0 || giftProgress(3, 0) <= giftProgress(3, 5) || giftProgress(5.2, 5) != 1 {
		t.Fatal("gift ordering")
	}
}
func TestDeterministicRNG(t *testing.T) {
	a, b := NewRNG(12), NewRNG(12)
	for i := 0; i < 100; i++ {
		if a.Unit() != b.Unit() {
			t.Fatal("not deterministic")
		}
	}
}
func TestInvalidOptions(t *testing.T) {
	for _, args := range [][]string{{"--snow", "NaN"}, {"--snow", "inf"}, {"--snow", "3"}, {"--fireworks", "0"}, {"--frames", "0"}, {"--trace", "x.csv"}, {"--fps", "-1"}, {"--size", "100x100"}} {
		if _, err := ParseOptions(args); err == nil {
			t.Fatal(args)
		}
	}
	o, e := ParseOptions([]string{"--headless"})
	if e != nil || o.Frames != 360 {
		t.Fatal(o, e)
	}
}
func TestLoadAssetsAndRender(t *testing.T) {
	a, err := LoadAssets()
	if err != nil {
		t.Fatal(err)
	}
	if len(a.Gifts) != 6 || len(a.Lamps) != 210 || len(a.Foliage) == 0 || a.Glyphs[22]['*'] == nil {
		t.Fatal("missing assets")
	}
	s := NewScene(12, false)
	im := NewImage(W, H)
	for i := 0; i < 540; i++ {
		s.Update(1.0 / 60)
	}
	s.Draw(im, a)
	if im.Pix[3] != 255 {
		t.Fatal("frame not opaque")
	}
	sum := uint64(0)
	for _, v := range im.Pix {
		sum += uint64(v)
	}
	if sum < W*H*255 || math.IsNaN(s.Time) {
		t.Fatal("invalid frame")
	}
}
