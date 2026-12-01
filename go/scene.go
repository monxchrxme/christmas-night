package main

import "math"

const (
	W    = 1280
	H    = 960
	CX   = 640.0
	TOP  = 159.0
	BASE = 852.0
	TAU  = math.Pi * 2
)

type RNG struct{ state uint64 }

func NewRNG(seed uint64) RNG { return RNG{seed + 0x9e3779b97f4a7c15} }
func (r *RNG) Unit() float64 {
	x := r.state
	x ^= x >> 12
	x ^= x << 25
	x ^= x >> 27
	r.state = x
	return float64((x*2685821657736338717)>>11) / float64(uint64(1)<<53)
}
func (r *RNG) Range(a, b float64) float64 { return a + (b-a)*r.Unit() }
func (r *RNG) Int(a, b int) int           { return a + int(r.Unit()*float64(b-a)) }

type Snow struct {
	X, Y, Speed, Phase float64
	Depth              int
	Ch                 byte
}
type Spark struct {
	VX, VY, Life, Phase, Rate, Intensity float64
	Style                                int
}
type Firework struct {
	Active                     bool
	Color                      int
	Age, X, Y, Rotation, Speed float64
	Sparks                     []Spark
}

func NewFirework(color int, rng *RNG) Firework {
	f := Firework{Color: color, Age: 5, Speed: 1, Sparks: make([]Spark, 680)}
	for i := range f.Sparks {
		angle, z := rng.Range(0, TAU), rng.Range(-1, 1)
		speed := rng.Range(260, 340) * math.Sqrt(1-z*z)
		if rng.Unit() < 0.16 {
			speed *= rng.Range(.3, .75)
		}
		style := 0
		switch v := rng.Unit(); {
		case v < .46:
			style = 0
		case v < .73:
			style = 1
		case v < .88:
			style = 2
		default:
			style = 3
		}
		f.Sparks[i] = Spark{VX: math.Cos(angle) * speed, VY: math.Sin(angle) * speed, Life: rng.Range(1.55, 3.8), Phase: rng.Range(0, TAU), Rate: rng.Range(10, 25), Intensity: rng.Range(.75, 1), Style: style}
	}
	return f
}
func (f *Firework) Reset(x, y float64, rng *RNG, launch bool) {
	f.Active = true
	f.X, f.Y = x, y
	f.Age = 0
	if launch {
		f.Age = -.7
	}
	f.Rotation = rng.Range(0, TAU)
	f.Speed = rng.Range(.83, 1.13)
}
func motion(t float64) (float64, float64) {
	travel := (1 - math.Exp(-.85*t)) / .85
	return travel, 78 / .85 * (t - travel)
}
func (f *Firework) Draw(out *Image, a *Assets) {
	if !f.Active {
		return
	}
	age := f.Age
	if age < 0 {
		y := f.Y + math.Pow(-age/.7, 1.5)*(H-f.Y)
		out.Blit(a.Rockets[f.Color], int(f.X)-18, int(y)-18, 255, true)
		return
	}
	if age < .25 {
		level := int(math.Round(clamp((1-age*4)*8, 0, 8)))
		out.Blit(a.Flashes[f.Color][level], int(f.X)-80, int(f.Y)-80, 255, true)
	}
	times := [3]float64{age, math.Max(0, age-.045), math.Max(0, age-.10)}
	var travel, fall [3]float64
	for i, t := range times {
		travel[i], fall[i] = motion(t)
	}
	cos, sin := math.Cos(f.Rotation)*f.Speed, math.Sin(f.Rotation)*f.Speed
	for i := range f.Sparks {
		p := &f.Sparks[i]
		if age >= p.Life {
			continue
		}
		dx, dy := p.VX*cos-p.VY*sin, p.VX*sin+p.VY*cos
		fade := math.Pow(math.Min(1, (p.Life-age)/p.Life*2.1), .7)
		flicker := .82 + .18*math.Sin(p.Phase+age*p.Rate)
		level := int(clamp(15*fade*p.Intensity*flicker, 1, 15))
		for j := 0; j < 3; j++ {
			l, style := level, p.Style
			if j == 1 {
				l = int(float64(level) * .55)
				style = 0
			} else if j == 2 {
				l = int(float64(level) * .23)
				style = 0
			}
			if l == 0 {
				continue
			}
			out.Blit(a.SparkSprites[f.Color][style][l], int(f.X+dx*travel[j]-7), int(f.Y+dy*travel[j]+fall[j]-7), 255, true)
		}
	}
}

type Scene struct {
	Time, SnowLevel        float64
	FireworkLevel          int
	AutoFireworks, Reduced bool
	Fireworks              []Firework
	RNG                    RNG
	Snow                   []Snow
	NextFirework, Side     float64
}

func NewScene(seed uint64, reduced bool) *Scene {
	s := &Scene{SnowLevel: 1, FireworkLevel: 2, AutoFireworks: !reduced, Reduced: reduced, RNG: NewRNG(seed), NextFirework: 5.4, Side: -1, Snow: make([]Snow, 3200), Fireworks: make([]Firework, 0, 12)}
	for i := range s.Snow {
		depth := 0
		switch v := s.RNG.Unit(); {
		case v < .43:
			depth = 0
		case v < .83:
			depth = 1
		default:
			depth = 2
		}
		s.Snow[i] = Snow{X: s.RNG.Range(-30, W+30), Y: s.RNG.Range(0, H), Speed: s.RNG.Range(18, 34) * (1 + float64(depth)*.75), Phase: s.RNG.Range(0, TAU), Depth: depth, Ch: []byte("..+*")[s.RNG.Int(0, 4)]}
	}
	for c := 0; c < 4; c++ {
		for j := 0; j < 3; j++ {
			s.Fireworks = append(s.Fireworks, NewFirework(c, &s.RNG))
		}
	}
	return s
}
func (s *Scene) Restart() {
	s.Time = 0
	s.NextFirework = 5.4
	s.Side = -1
	for i := range s.Fireworks {
		s.Fireworks[i].Active = false
	}
	for i := range s.Snow {
		s.Snow[i].X = s.RNG.Range(-30, W+30)
		s.Snow[i].Y = s.RNG.Range(0, H)
	}
}
func (s *Scene) SetSnow(value float64)     { s.SnowLevel = clamp(value, 0, 2.5) }
func (s *Scene) ChangeFireworks(delta int) { s.FireworkLevel = max(1, min(5, s.FireworkLevel+delta)) }
func (s *Scene) ToggleAuto() {
	s.AutoFireworks = !s.AutoFireworks
	if s.AutoFireworks {
		s.NextFirework = s.Time
	}
}
func (s *Scene) Burst(pos *[2]float64, launch bool) {
	var x, y float64
	if pos != nil {
		x, y = pos[0], pos[1]
	} else {
		x = CX + s.Side*s.RNG.Range(365, 440)
		s.Side *= -1
		y = s.RNG.Range(230, 400)
	}
	color := s.RNG.Int(0, 4)
	index := -1
	oldest := -1.0
	for i := range s.Fireworks {
		f := &s.Fireworks[i]
		if f.Color != color {
			continue
		}
		if !f.Active {
			index = i
			break
		}
		if f.Age >= oldest {
			oldest = f.Age
			index = i
		}
	}
	s.Fireworks[index].Reset(x, y, &s.RNG, launch)
}
func (s *Scene) Update(dt float64) {
	s.Time += dt
	if !s.Reduced {
		wind := 11 + math.Sin(s.Time*.17)*15
		for i := range s.Snow {
			f := &s.Snow[i]
			f.Y += f.Speed * dt
			f.X += (wind + math.Sin(s.Time*.65+f.Phase)*12) * dt * (1 + float64(f.Depth)*.35)
			if f.Y > H+15 {
				f.Y = -15
			}
			f.X = math.Mod(f.X+30, W+60)
			if f.X < 0 {
				f.X += W + 60
			}
			f.X -= 30
		}
	}
	if s.AutoFireworks && s.Time >= s.NextFirework {
		s.Burst(nil, true)
		interval := s.RNG.Range(1.35, 1.85) / (.65 + float64(s.FireworkLevel)*.35)
		if int(s.Time)%34 >= 27 {
			interval *= .6
		}
		s.NextFirework = s.Time + interval
	}
	for i := range s.Fireworks {
		f := &s.Fireworks[i]
		if f.Active {
			f.Age += dt
			if f.Age >= 4 {
				f.Active = false
			}
		}
	}
}
func (s *Scene) Sway(y float64) int {
	u := clamp((y-TOP)/(BASE-TOP), 0, 1)
	return int(math.Round(math.Sin(s.Time*.8+u*2.2) * (1 - u) * 3))
}
func (s *Scene) DrawSnow(out *Image, a *Assets, depth int) {
	fraction := math.Min(1, s.SnowLevel*.45)
	count := 0
	for i := range s.Snow {
		if s.Snow[i].Depth == depth {
			count++
		}
	}
	limit := int(float64(count) * fraction)
	color := [3]Color{{94, 133, 167}, {181, 208, 228}, {245, 252, 255}}[depth]
	variant := int(clamp((s.SnowLevel-1)*1.6, 0, 2))
	size := 8
	if depth == 1 {
		size = 10
	} else if depth == 2 {
		size = [3]int{12, 17, 22}[variant]
	}
	seen := 0
	for i := range s.Snow {
		f := &s.Snow[i]
		if f.Depth != depth {
			continue
		}
		if seen >= limit {
			break
		}
		seen++
		a.Char(out, f.Ch, f.X, f.Y, color, size)
	}
}
func giftProgress(t float64, index int) float64 { return ease((t - 2.3 - float64(index)*.36) / .65) }
func (s *Scene) Draw(out *Image, a *Assets) {
	ready := s.Time >= 5.2 || s.Reduced
	if ready {
		copy(out.Pix, a.Ambient.Pix)
	} else {
		copy(out.Pix, a.Background.Pix)
	}
	s.DrawSnow(out, a, 0)
	for i := range s.Fireworks {
		s.Fireworks[i].Draw(out, a)
	}
	reveal := 1.0
	if !s.Reduced {
		reveal = ease(s.Time / 2.4)
	}
	cutoff := int(BASE - (BASE-TOP+8)*reveal)
	if ready {
		for _, p := range a.Foliage {
			out.Blit(p, p.X+s.Sway(float64(p.Y)+8), p.Y, 255, false)
		}
	} else {
		out.BlitArea(a.TreeGlow, 0, cutoff, 0, cutoff, W, H-cutoff, 255, true)
		out.BlitArea(a.Tree, 0, cutoff, 0, cutoff, W, H-cutoff, 255, false)
		if s.Time > 1.4 {
			height := int(math.Round(ease((s.Time-1.4)/2) * (BASE - TOP + 50)))
			out.BlitArea(a.Decorations, 0, TOP-20, 0, TOP-20, W, height, 255, false)
		}
		for i, g := range a.Gifts {
			p := giftProgress(s.Time, i)
			if p > 0 {
				out.Blit(g, g.X, g.Y+int(math.Round((1-p)*25)), byte(math.Round(p*255)), false)
			}
		}
	}
	for _, l := range a.Lamps {
		if l.Y < float64(cutoff) || !l.Front {
			continue
		}
		level := min(7, int((math.Sin(s.Time*2.2+l.Phase)*.5+.5)*8))
		dx := 0
		if ready {
			dx = s.Sway(l.Y)
		}
		out.Blit(a.LampSprites[l.Color][level], int(l.X)-17+dx, int(l.Y)-17, 255, true)
	}
	if s.Time > 4.4 || s.Reduced {
		out.Blit(a.Stars[int(s.Time*20)%48], CX-90+s.Sway(TOP), TOP-104, 255, true)
	}
	if ready {
		for _, g := range a.Gifts {
			out.Blit(g, g.X, g.Y, 255, false)
		}
	}
	s.DrawSnow(out, a, 1)
	s.DrawSnow(out, a, 2)
}
