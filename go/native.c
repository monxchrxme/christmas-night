#include "native.h"
#include <SDL2/SDL.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef __APPLE__
#include <CoreFoundation/CoreFoundation.h>
#include <CoreGraphics/CoreGraphics.h>
#include <unistd.h>
#endif
struct WnNative {
  SDL_Window *window;
  SDL_Renderer *renderer;
  SDL_Texture *texture;
  int fullscreen, ww, wh, start_display;
  SDL_RendererInfo info;
};
static int clampi(int n, int a, int b) {
  if (b < a)
    b = a;
  return n < a ? a : n > b ? b : n;
}
static SDL_Rect inner(SDL_Rect b) {
  b.x += 16;
  b.y += 40;
  b.w = b.w > 32 ? b.w - 32 : 1;
  b.h = b.h > 56 ? b.h - 56 : 1;
  return b;
}
static int bounds(int index, SDL_Rect *b) {
  if (SDL_GetDisplayUsableBounds(index, b) < 0)
    return SDL_GetDisplayBounds(index, b);
  return 0;
}
static void fit(SDL_Rect b, int *w, int *h) {
  b = inner(b);
  double s = fmin(1., fmin((double)b.w / *w, (double)b.h / *h));
  *w = (int)round(*w * s);
  *h = (int)round(*h * s);
  if (*w < 1)
    *w = 1;
  if (*h < 1)
    *h = 1;
}
static void place(SDL_Rect b, int w, int h, int cx, int cy, int *x, int *y) {
  b = inner(b);
  *x = clampi(cx - w / 2, b.x, b.x + b.w - w);
  *y = clampi(cy - h / 2, b.y, b.y + b.h - h);
}
#ifdef __APPLE__
static double num(CFDictionaryRef d, CFStringRef key, double fallback) {
  CFNumberRef n = (CFNumberRef)CFDictionaryGetValue(d, key);
  double value = fallback;
  if (n)
    CFNumberGetValue(n, kCFNumberDoubleType, &value);
  return value;
}
static int launch_rect(SDL_Rect *out) {
  int pids[256], count = 0;
  pids[count++] = (int)getpid();
  pids[count++] = (int)getppid();
  int ids[16384], parents[16384], n = 0;
  FILE *ps = popen("/bin/ps -axo pid=,ppid=", "r");
  if (ps) {
    while (n < 16384 && fscanf(ps, "%d %d", &ids[n], &parents[n]) == 2)
      n++;
    pclose(ps);
  }
  int current = (int)getppid();
  for (int step = 0; step < 254; step++) {
    int parent = 0;
    for (int i = 0; i < n; i++)
      if (ids[i] == current) {
        parent = parents[i];
        break;
      }
    if (parent <= 1)
      break;
    int seen = 0;
    for (int i = 0; i < count; i++)
      if (pids[i] == parent)
        seen = 1;
    if (seen)
      break;
    pids[count++] = parent;
    current = parent;
  }
  CFArrayRef list = CGWindowListCopyWindowInfo(
      kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements,
      kCGNullWindowID);
  if (!list)
    return 0;
  SDL_Rect first = {0};
  int have_first = 0, found = 0;
  for (CFIndex i = 0; i < CFArrayGetCount(list); i++) {
    CFDictionaryRef d = (CFDictionaryRef)CFArrayGetValueAtIndex(list, i);
    if (num(d, kCGWindowLayer, 0) != 0 || num(d, kCGWindowAlpha, 1) <= 0)
      continue;
    CFDictionaryRef bd =
        (CFDictionaryRef)CFDictionaryGetValue(d, kCGWindowBounds);
    CGRect r;
    if (!bd || !CGRectMakeWithDictionaryRepresentation(bd, &r) ||
        r.size.width < 160 || r.size.height < 120)
      continue;
    SDL_Rect rect = {(int)round(r.origin.x), (int)round(r.origin.y),
                     (int)round(r.size.width), (int)round(r.size.height)};
    if (!have_first) {
      first = rect;
      have_first = 1;
    }
    int pid = (int)num(d, kCGWindowOwnerPID, 0);
    for (int j = 0; j < count; j++)
      if (pids[j] == pid) {
        *out = rect;
        found = 1;
        break;
      }
    if (found)
      break;
  }
  CFRelease(list);
  if (!found && have_first) {
    *out = first;
    found = 1;
  }
  return found;
}
#else
static int launch_rect(SDL_Rect *out) {
  (void)out;
  return 0;
}
#endif
static int select_display(SDL_Rect r) {
  int selected = 0;
  int64_t best = -1;
  SDL_Point center = {r.x + r.w / 2, r.y + r.h / 2};
  for (int i = 0; i < SDL_GetNumVideoDisplays(); i++) {
    SDL_Rect b, o;
    if (SDL_GetDisplayBounds(i, &b) < 0)
      continue;
    if (SDL_PointInRect(&center, &b))
      return i;
    if (SDL_IntersectRect(&b, &r, &o)) {
      int64_t area = (int64_t)o.w * o.h;
      if (area > best) {
        selected = i;
        best = area;
      }
    }
  }
  return selected;
}
WnNative *wn_open(int w, int h, int full, int software, int display_index,
                  const char *title) {
  SDL_Rect launch;
  int have_launch = launch_rect(&launch);
  if (SDL_Init(SDL_INIT_VIDEO) < 0)
    return NULL;
  SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "1");
  SDL_SetHint(SDL_HINT_VIDEO_MINIMIZE_ON_FOCUS_LOSS, "0");
  SDL_StopTextInput();
  if (!have_launch) {
    SDL_GetGlobalMouseState(&launch.x, &launch.y);
    launch.w = launch.h = 1;
  }
  int index = display_index >= 0 ? display_index : select_display(launch);
  SDL_Rect b;
  if (bounds(index, &b) < 0)
    return NULL;
  fit(b, &w, &h);
  int x, y;
  SDL_Rect usable = inner(b);
  place(b, w, h, usable.x + usable.w / 2, usable.y + usable.h / 2, &x, &y);
  WnNative *n = calloc(1, sizeof(*n));
  if (!n)
    return NULL;
  n->ww = w;
  n->wh = h;
  n->start_display = index;
  n->window = SDL_CreateWindow(title, x, y, w, h, SDL_WINDOW_RESIZABLE);
  if (!n->window) {
    wn_close(n);
    return NULL;
  }
  n->renderer = SDL_CreateRenderer(n->window, -1,
                                   software ? SDL_RENDERER_SOFTWARE
                                            : SDL_RENDERER_ACCELERATED);
  if (!n->renderer && !software)
    n->renderer = SDL_CreateRenderer(n->window, -1, SDL_RENDERER_SOFTWARE);
  if (!n->renderer) {
    wn_close(n);
    return NULL;
  }
  SDL_GetRendererInfo(n->renderer, &n->info);
  n->texture = SDL_CreateTexture(n->renderer, SDL_PIXELFORMAT_RGBA32,
                                 SDL_TEXTUREACCESS_STREAMING, 1280, 960);
  if (!n->texture) {
    wn_close(n);
    return NULL;
  }
  if (full) {
    if (SDL_SetWindowFullscreen(n->window, SDL_WINDOW_FULLSCREEN_DESKTOP) < 0) {
      wn_close(n);
      return NULL;
    }
    n->fullscreen = 1;
  }
  SDL_RaiseWindow(n->window);
  return n;
}
const char *wn_error(void) { return SDL_GetError(); }
static int key(SDL_Scancode s) {
  switch (s) {
  case SDL_SCANCODE_ESCAPE:
    return WN_ESCAPE;
  case SDL_SCANCODE_SPACE:
    return WN_SPACE;
  case SDL_SCANCODE_A:
    return WN_A;
  case SDL_SCANCODE_F:
    return WN_F;
  case SDL_SCANCODE_R:
    return WN_R;
  case SDL_SCANCODE_H:
    return WN_H;
  case SDL_SCANCODE_EQUALS:
  case SDL_SCANCODE_KP_PLUS:
  case SDL_SCANCODE_UP:
    return WN_PLUS;
  case SDL_SCANCODE_MINUS:
  case SDL_SCANCODE_KP_MINUS:
  case SDL_SCANCODE_DOWN:
    return WN_MINUS;
  case SDL_SCANCODE_0:
  case SDL_SCANCODE_KP_0:
    return WN_ZERO;
  case SDL_SCANCODE_LEFTBRACKET:
    return WN_LEFT;
  case SDL_SCANCODE_RIGHTBRACKET:
    return WN_RIGHT;
  default:
    return 0;
  }
}
int wn_poll(WnNative *n, WnEvent *out) {
  (void)n;
  SDL_Event e;
  while (SDL_PollEvent(&e)) {
    memset(out, 0, sizeof(*out));
    if (e.type == SDL_QUIT || (e.type == SDL_WINDOWEVENT &&
                               e.window.event == SDL_WINDOWEVENT_CLOSE)) {
      out->type = WN_QUIT;
      return 1;
    }
    if (e.type == SDL_KEYDOWN) {
      out->type = WN_KEY;
      out->key = key(e.key.keysym.scancode);
      out->modifier = (e.key.keysym.mod & (KMOD_CTRL | KMOD_GUI)) != 0;
      out->repeat = e.key.repeat;
      return 1;
    }
    if (e.type == SDL_MOUSEBUTTONDOWN && e.button.button == SDL_BUTTON_LEFT) {
      out->type = WN_CLICK;
      out->x = e.button.x;
      out->y = e.button.y;
      return 1;
    }
  }
  return 0;
}
static SDL_Rect viewport(int w, int h) {
  double s = fmin(w / 1280., h / 960.);
  int ww = (int)round(1280 * s), hh = (int)round(960 * s);
  SDL_Rect r = {(w - ww) / 2, (h - hh) / 2, ww, hh};
  return r;
}
int wn_present(WnNative *n, const uint8_t *pixels) {
  if (SDL_UpdateTexture(n->texture, NULL, pixels, 1280 * 4) < 0)
    return -1;
  int w, h;
  if (SDL_GetRendererOutputSize(n->renderer, &w, &h) < 0)
    return -1;
  SDL_Rect r = viewport(w, h);
  SDL_SetRenderDrawColor(n->renderer, 2, 5, 11, 255);
  SDL_RenderClear(n->renderer);
  if (SDL_RenderCopy(n->renderer, n->texture, NULL, &r) < 0)
    return -1;
  SDL_RenderPresent(n->renderer);
  return 0;
}
int wn_fullscreen(WnNative *n) {
  if (n->fullscreen) {
    if (SDL_SetWindowFullscreen(n->window, 0) < 0)
      return -1;
    SDL_SetWindowSize(n->window, n->ww, n->wh);
  } else {
    SDL_GetWindowSize(n->window, &n->ww, &n->wh);
    if (SDL_SetWindowFullscreen(n->window, SDL_WINDOW_FULLSCREEN_DESKTOP) < 0)
      return -1;
  }
  n->fullscreen = !n->fullscreen;
  return 0;
}
int wn_resize(WnNative *n, double factor, int reset) {
  SDL_Rect b;
  int index = SDL_GetWindowDisplayIndex(n->window);
  if (index < 0 || bounds(index, &b) < 0)
    return -1;
  int x, y, w, h;
  SDL_GetWindowPosition(n->window, &x, &y);
  SDL_GetWindowSize(n->window, &w, &h);
  int cx = x + w / 2, cy = y + h / 2;
  if (n->fullscreen) {
    w = n->ww;
    h = n->wh;
  }
  if (reset) {
    w = 1280;
    h = 960;
  } else {
    factor = fmax(factor, fmax(640. / w, 480. / h));
    w = (int)round(w * factor);
    h = (int)round(h * factor);
  }
  fit(b, &w, &h);
  place(b, w, h, cx, cy, &x, &y);
  if (n->fullscreen && wn_fullscreen(n) < 0)
    return -1;
  SDL_SetWindowSize(n->window, w, h);
  SDL_SetWindowPosition(n->window, x, y);
  n->ww = w;
  n->wh = h;
  return 0;
}
int wn_scene_point(WnNative *n, int x, int y, double *sx, double *sy) {
  int w, h;
  SDL_GetWindowSize(n->window, &w, &h);
  SDL_Rect r = viewport(w, h);
  SDL_Point p = {x, y};
  if (!SDL_PointInRect(&p, &r) || r.w <= 0 || r.h <= 0)
    return 0;
  *sx = (x - r.x) * 1280. / r.w;
  *sy = (y - r.y) * 960. / r.h;
  return 1;
}
void wn_size(WnNative *n, int *w, int *h) {
  SDL_GetWindowSize(n->window, w, h);
}
void wn_position(WnNative *n, int *x, int *y) {
  SDL_GetWindowPosition(n->window, x, y);
}
int wn_display(WnNative *n) { return n->start_display; }
int wn_vsync(WnNative *n) {
  return (n->info.flags & SDL_RENDERER_PRESENTVSYNC) != 0;
}
const char *wn_backend(WnNative *n) { return n->info.name; }
const char *wn_sdl_version(void) {
  static char b[32];
  SDL_version v;
  SDL_GetVersion(&v);
  snprintf(b, sizeof(b), "%d.%d.%d", v.major, v.minor, v.patch);
  return b;
}
void wn_close(WnNative *n) {
  if (!n)
    return;
  if (n->texture)
    SDL_DestroyTexture(n->texture);
  if (n->renderer)
    SDL_DestroyRenderer(n->renderer);
  if (n->window)
    SDL_DestroyWindow(n->window);
  free(n);
  SDL_Quit();
}
