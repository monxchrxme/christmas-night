package main

import (
	"image"
	"image/png"
	"math"
	"os"
	"path/filepath"
)

type Color [3]uint8

type Image struct {
	W, H int
	Pix  []byte
	X, Y int
}

func NewImage(w, h int) *Image        { return &Image{W: w, H: h, Pix: make([]byte, w*h*4)} }
func clamp(v, lo, hi float64) float64 { return math.Max(lo, math.Min(hi, v)) }
func ease(v float64) float64          { v = clamp(v, 0, 1); return v * v * (3 - 2*v) }
func (im *Image) Pixel(x, y int, c Color, alpha uint8, add bool) {
	if x < 0 || y < 0 || x >= im.W || y >= im.H || alpha == 0 {
		return
	}
	i := (y*im.W + x) * 4
	if add {
		for j := 0; j < 3; j++ {
			v := int(im.Pix[i+j]) + int(c[j])*int(alpha)/255
			if v > 255 {
				v = 255
			}
			im.Pix[i+j] = byte(v)
		}
		if alpha > im.Pix[i+3] {
			im.Pix[i+3] = alpha
		}
	} else if alpha == 255 || im.Pix[i+3] == 0 {
		im.Pix[i], im.Pix[i+1], im.Pix[i+2], im.Pix[i+3] = c[0], c[1], c[2], alpha
	} else {
		sa, da := uint32(alpha), uint32(im.Pix[i+3])
		a := sa + da*(255-sa)/255
		for j := 0; j < 3; j++ {
			im.Pix[i+j] = byte((uint32(c[j])*sa + uint32(im.Pix[i+j])*da*(255-sa)/255) / a)
		}
		im.Pix[i+3] = byte(a)
	}
}
func (im *Image) Fill(c Color) {
	for i := 0; i < len(im.Pix); i += 4 {
		im.Pix[i], im.Pix[i+1], im.Pix[i+2], im.Pix[i+3] = c[0], c[1], c[2], 255
	}
}
func (im *Image) Blit(src *Image, x, y int, alpha uint8, add bool) {
	im.BlitArea(src, x, y, 0, 0, src.W, src.H, alpha, add)
}
func (im *Image) BlitArea(src *Image, x, y, sx, sy, w, h int, alpha uint8, add bool) {
	x0, y0 := max(0, -x, -sx), max(0, -y, -sy)
	x1, y1 := min(w, im.W-x, src.W-sx), min(h, im.H-y, src.H-sy)
	for yy := y0; yy < y1; yy++ {
		for xx := x0; xx < x1; xx++ {
			i := ((sy+yy)*src.W + sx + xx) * 4
			a := uint8(uint16(src.Pix[i+3]) * uint16(alpha) / 255)
			if a != 0 {
				im.Pixel(x+xx, y+yy, Color{src.Pix[i], src.Pix[i+1], src.Pix[i+2]}, a, add)
			}
		}
	}
}
func (im *Image) BlitTint(src *Image, x, y int, c Color) {
	x0, y0 := max(0, -x), max(0, -y)
	x1, y1 := min(src.W, im.W-x), min(src.H, im.H-y)
	for yy := y0; yy < y1; yy++ {
		for xx := x0; xx < x1; xx++ {
			i := (yy*src.W + xx) * 4
			a := src.Pix[i+3]
			if a != 0 {
				im.Pixel(x+xx, y+yy, c, a, false)
			}
		}
	}
}
func (im *Image) Resized(w, h int) *Image {
	out := NewImage(w, h)
	at := func(x, y, j int) float64 { return float64(im.Pix[(min(y, im.H-1)*im.W+min(x, im.W-1))*4+j]) }
	for y := 0; y < h; y++ {
		fy := math.Max(0, (float64(y)+0.5)*float64(im.H)/float64(h)-0.5)
		y0 := int(fy)
		dy := fy - float64(y0)
		for x := 0; x < w; x++ {
			fx := math.Max(0, (float64(x)+0.5)*float64(im.W)/float64(w)-0.5)
			x0 := int(fx)
			dx := fx - float64(x0)
			for j := 0; j < 4; j++ {
				out.Pix[(y*w+x)*4+j] = byte(math.Round((at(x0, y0, j)*(1-dx)+at(x0+1, y0, j)*dx)*(1-dy) + (at(x0, y0+1, j)*(1-dx)+at(x0+1, y0+1, j)*dx)*dy))
			}
		}
	}
	return out
}
func (im *Image) Save(path string) error {
	if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
		return err
	}
	f, err := os.Create(path)
	if err != nil {
		return err
	}
	defer f.Close()
	rgba := &image.RGBA{Pix: im.Pix, Stride: im.W * 4, Rect: image.Rect(0, 0, im.W, im.H)}
	return png.Encode(f, rgba)
}
