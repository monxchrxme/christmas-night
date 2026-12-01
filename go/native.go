package main

/*
#cgo darwin CFLAGS: -I/opt/homebrew/include -I/usr/local/include
#cgo darwin LDFLAGS: -L/opt/homebrew/lib -L/usr/local/lib -lSDL2 -framework CoreGraphics -framework CoreFoundation -Wl,-rpath,/opt/homebrew/lib -Wl,-rpath,/usr/local/lib
#cgo linux pkg-config: sdl2
#include <stdlib.h>
#include "native.h"
*/
import "C"
import (
	"fmt"
	"unsafe"
)

type Native struct{ ptr *C.WnNative }
type NativeEvent struct{ Type, Key, Modifier, Repeat, X, Y int }

const (
	EvQuit  = 1
	EvKey   = 2
	EvClick = 3
)
const (
	KeyEscape = 1
	KeySpace  = 2
	KeyA      = 3
	KeyF      = 4
	KeyR      = 5
	KeyH      = 6
	KeyPlus   = 7
	KeyMinus  = 8
	KeyZero   = 9
	KeyLeft   = 10
	KeyRight  = 11
)

func OpenNative(o *Options) (*Native, error) {
	title := C.CString("Winter Night · ASCII Christmas · Go")
	defer C.free(unsafe.Pointer(title))
	p := C.wn_open(C.int(o.Width), C.int(o.Height), boolInt(o.Fullscreen), boolInt(o.Software), C.int(o.Display), title)
	if p == nil {
		return nil, fmt.Errorf("SDL: %s", C.GoString(C.wn_error()))
	}
	return &Native{p}, nil
}
func boolInt(b bool) C.int {
	if b {
		return 1
	}
	return 0
}
func (n *Native) Close() {
	if n != nil && n.ptr != nil {
		C.wn_close(n.ptr)
		n.ptr = nil
	}
}
func (n *Native) Poll() (NativeEvent, bool) {
	var e C.WnEvent
	if C.wn_poll(n.ptr, &e) == 0 {
		return NativeEvent{}, false
	}
	return NativeEvent{int(e._type), int(e.key), int(e.modifier), int(e.repeat), int(e.x), int(e.y)}, true
}
func (n *Native) Present(im *Image) error {
	if C.wn_present(n.ptr, (*C.uint8_t)(unsafe.Pointer(&im.Pix[0]))) < 0 {
		return fmt.Errorf("SDL present: %s", C.GoString(C.wn_error()))
	}
	return nil
}
func (n *Native) Resize(factor float64, reset bool) error {
	if C.wn_resize(n.ptr, C.double(factor), boolInt(reset)) < 0 {
		return fmt.Errorf("SDL resize: %s", C.GoString(C.wn_error()))
	}
	return nil
}
func (n *Native) Fullscreen() error {
	if C.wn_fullscreen(n.ptr) < 0 {
		return fmt.Errorf("SDL fullscreen: %s", C.GoString(C.wn_error()))
	}
	return nil
}
func (n *Native) ScenePoint(x, y int) ([2]float64, bool) {
	var sx, sy C.double
	ok := C.wn_scene_point(n.ptr, C.int(x), C.int(y), &sx, &sy) != 0
	return [2]float64{float64(sx), float64(sy)}, ok
}
func (n *Native) Size() [2]int {
	var w, h C.int
	C.wn_size(n.ptr, &w, &h)
	return [2]int{int(w), int(h)}
}
func (n *Native) Position() [2]int {
	var x, y C.int
	C.wn_position(n.ptr, &x, &y)
	return [2]int{int(x), int(y)}
}
func (n *Native) Backend() string { return C.GoString(C.wn_backend(n.ptr)) }
func (n *Native) Display() int    { return int(C.wn_display(n.ptr)) }
func (n *Native) VSync() bool     { return C.wn_vsync(n.ptr) != 0 }
func SDLVersion() string          { return C.GoString(C.wn_sdl_version()) }
