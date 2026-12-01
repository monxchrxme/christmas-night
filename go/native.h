#ifndef WINTER_NATIVE_H
#define WINTER_NATIVE_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct WnNative WnNative;
typedef struct {
  int type, key, modifier, repeat, x, y;
} WnEvent;
enum { WN_NONE = 0, WN_QUIT = 1, WN_KEY = 2, WN_CLICK = 3 };
enum {
  WN_ESCAPE = 1,
  WN_SPACE,
  WN_A,
  WN_F,
  WN_R,
  WN_H,
  WN_PLUS,
  WN_MINUS,
  WN_ZERO,
  WN_LEFT,
  WN_RIGHT
};
/* display_index=-1 chooses the screen of the launching terminal, before SDL
 * activation. */
WnNative *wn_open(int width, int height, int fullscreen, int software,
                  int display_index, const char *title);
const char *wn_error(void);
int wn_poll(WnNative *, WnEvent *);
int wn_present(WnNative *, const uint8_t *rgba);
int wn_resize(WnNative *, double factor, int reset);
int wn_fullscreen(WnNative *);
int wn_scene_point(WnNative *, int x, int y, double *sx, double *sy);
void wn_size(WnNative *, int *width, int *height);
void wn_position(WnNative *, int *x, int *y);
int wn_display(WnNative *);
int wn_vsync(WnNative *);
const char *wn_backend(WnNative *);
const char *wn_sdl_version(void);
void wn_close(WnNative *);
#ifdef __cplusplus
}
#endif
#endif
