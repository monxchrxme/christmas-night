package main

import (
	"bytes"
	"compress/gzip"
	"embed"
	"encoding/binary"
	"fmt"
	"io"
	"strconv"
	"strings"
)

//go:embed assets/scene.pack.gz
var assetFiles embed.FS

type Lamp struct {
	X, Y, Phase float64
	Color       int
	Front       bool
}
type Assets struct {
	Background, Ambient, Tree, Decorations, TreeGlow *Image
	Foliage, Gifts                                   []*Image
	Stars                                            [48]*Image
	Lamps                                            []Lamp
	LampSprites                                      [3][8]*Image
	SparkSprites                                     [4][4][16]*Image
	Flashes                                          [4][9]*Image
	Rockets                                          [4]*Image
	Glyphs                                           [23][128]*Image
}

func LoadAssets() (*Assets, error) {
	packed, err := assetFiles.ReadFile("assets/scene.pack.gz")
	if err != nil {
		return nil, err
	}
	gz, err := gzip.NewReader(bytes.NewReader(packed))
	if err != nil {
		return nil, err
	}
	defer gz.Close()
	r := io.Reader(gz)
	var magic [8]byte
	if _, err = io.ReadFull(r, magic[:]); err != nil {
		return nil, err
	}
	if string(magic[:]) != "WNPK0001" {
		return nil, fmt.Errorf("invalid asset package")
	}
	var count uint32
	if err = binary.Read(r, binary.LittleEndian, &count); err != nil {
		return nil, err
	}
	if count > 4096 {
		return nil, fmt.Errorf("too many assets")
	}
	a := &Assets{}
	for i := uint32(0); i < count; i++ {
		var length uint16
		if err = binary.Read(r, binary.LittleEndian, &length); err != nil {
			return nil, err
		}
		if length > 200 {
			return nil, fmt.Errorf("asset name too long")
		}
		name := make([]byte, length)
		if _, err = io.ReadFull(r, name); err != nil {
			return nil, err
		}
		var dims [4]uint32
		if err = binary.Read(r, binary.LittleEndian, &dims); err != nil {
			return nil, err
		}
		w, h := int(dims[0]), int(dims[1])
		if w < 1 || h < 1 || w > 1280 || h > 960 {
			return nil, fmt.Errorf("invalid image dimensions %dx%d", w, h)
		}
		im := NewImage(w, h)
		im.X, im.Y = int(int32(dims[2])), int(int32(dims[3]))
		if _, err = io.ReadFull(r, im.Pix); err != nil {
			return nil, err
		}
		parts := strings.Split(string(name), "/")
		index := func(n int) int { v, _ := strconv.Atoi(parts[n]); return v }
		switch parts[0] {
		case "background":
			a.Background = im
		case "ambient":
			a.Ambient = im
		case "tree":
			a.Tree = im
		case "decorations":
			a.Decorations = im
		case "tree_glow":
			a.TreeGlow = im
		case "foliage":
			a.Foliage = append(a.Foliage, im)
		case "gift":
			a.Gifts = append(a.Gifts, im)
		case "star":
			a.Stars[index(1)] = im
		case "lamp":
			a.LampSprites[index(1)][index(2)] = im
		case "spark":
			a.SparkSprites[index(1)][index(2)][index(3)] = im
		case "flash":
			a.Flashes[index(1)][index(2)] = im
		case "rocket":
			a.Rockets[index(1)] = im
		case "glyph":
			a.Glyphs[index(1)][index(2)] = im
		default:
			return nil, fmt.Errorf("unknown asset %q", name)
		}
	}
	if err = binary.Read(r, binary.LittleEndian, &count); err != nil {
		return nil, err
	}
	if count > 4096 {
		return nil, fmt.Errorf("too many lamps")
	}
	a.Lamps = make([]Lamp, count)
	for i := range a.Lamps {
		var coords [3]float64
		var flags [2]uint32
		if err = binary.Read(r, binary.LittleEndian, &coords); err != nil {
			return nil, err
		}
		if err = binary.Read(r, binary.LittleEndian, &flags); err != nil {
			return nil, err
		}
		a.Lamps[i] = Lamp{X: coords[0], Y: coords[1], Phase: coords[2], Color: int(flags[0]), Front: flags[1] != 0}
	}
	if a.Background == nil || a.Ambient == nil || len(a.Foliage) == 0 || len(a.Gifts) != 6 {
		return nil, fmt.Errorf("incomplete assets")
	}
	return a, nil
}
func (a *Assets) Char(out *Image, ch byte, x, y float64, c Color, size int) {
	if size >= len(a.Glyphs) || int(ch) >= len(a.Glyphs[size]) {
		return
	}
	g := a.Glyphs[size][ch]
	if g != nil {
		out.BlitTint(g, int(x)-2, int(y)-2, c)
	}
}
func (a *Assets) Text(out *Image, text string, x, y float64, c Color, size int) {
	for _, ch := range []byte(text) {
		a.Char(out, ch, x, y, c, size)
		x += float64(size) * 0.602
	}
}
func (a *Assets) Panel(text string) *Image {
	w := int(float64(len(text))*7.3 + 32)
	out := NewImage(w, 32)
	out.Fill(Color{3, 8, 18})
	a.Text(out, text, 16, 8, Color{173, 195, 209}, 12)
	return out
}
