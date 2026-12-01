#define _POSIX_C_SOURCE 200809L
#include "native.h"
#include <errno.h>
#include <inttypes.h>
#include <math.h>
#include <png.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <zlib.h>
#define W 1280
#define H 960
#define TOP 159.
#define BASE 852.
#define CX 640.
#define TAU 6.283185307179586476925286766559
#define CHECK(condition)                                                       \
  do {                                                                         \
    if (!(condition))                                                          \
      die("Self-test failed: " #condition);                                    \
  } while (0)
#define SNOW_COUNT 3200
#define SPARK_COUNT 680
#define POOL_COUNT 12
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
typedef struct {
  int w, h, x, y;
  uint8_t *p;
} Image;
typedef struct {
  double x, y, phase;
  int color, front;
} Lamp;
typedef struct {
  Image *background, *ambient, *tree, *decorations, *tree_glow, *foliage[128],
      *gifts[6], *stars[48], *lamps[3][8], *sparks[4][4][16], *flashes[4][9],
      *rockets[4], *glyphs[23][128];
  int foliage_count, lamp_count;
  Lamp *lamp_data;
  Image *images;
  size_t image_count;
} Assets;
typedef struct {
  uint64_t state;
} Rng;
typedef struct {
  double x, y, speed, phase;
  int depth;
  uint8_t ch;
} Snow;
typedef struct {
  double vx, vy, life, phase, rate, intensity;
  int style;
} Spark;
typedef struct {
  int active, color;
  double age, x, y, rotation, speed;
  Spark sparks[SPARK_COUNT];
} Firework;
typedef struct {
  double time, snow_level, next_firework, side;
  int firework_level, auto_fireworks, reduced;
  Rng rng;
  Snow snow[SNOW_COUNT];
  Firework fireworks[POOL_COUNT];
} Scene;
typedef struct {
  int w, h, fullscreen, software, headless, reduced, fireworks, display, lock,
      self_test;
  uint64_t seed, frames;
  double benchmark, snow, fps;
  const char *trace, *screenshot, *assets;
} Options;
typedef struct {
  double *frame, *render, *present;
  size_t n, cap;
} Samples;
static void die(const char *message) {
  fprintf(stderr, "Ошибка: %s\n", message);
  exit(1);
}
static void *alloc(size_t n) {
  void *p = calloc(1, n);
  if (!p)
    die("Недостаточно памяти");
  return p;
}
static double now(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t))
    die("clock_gettime");
  return t.tv_sec + t.tv_nsec * 1e-9;
}
static void sleep_seconds(double seconds) {
  if (seconds <= 0)
    return;
  struct timespec t = {(time_t)seconds,
                       (long)((seconds - floor(seconds)) * 1e9)};
  while (nanosleep(&t, &t) && errno == EINTR) {
  }
}
static double clamp(double n, double low, double high) {
  return n < low ? low : n > high ? high : n;
}
static double ease(double n) {
  n = clamp(n, 0, 1);
  return n * n * (3 - 2 * n);
}
static uint64_t next_rng(Rng *r) {
  uint64_t x = r->state;
  x ^= x >> 12;
  x ^= x << 25;
  x ^= x >> 27;
  r->state = x;
  return x * UINT64_C(2685821657736338717);
}
static double unit(Rng *r) {
  return (double)(next_rng(r) >> 11) / (double)(UINT64_C(1) << 53);
}
static double range(Rng *r, double a, double b) {
  return a + (b - a) * unit(r);
}
static int integer(Rng *r, int a, int b) {
  return a + (int)(unit(r) * (b - a));
}
static Image image_new(int w, int h) {
  if (w <= 0 || h <= 0 || (size_t)w * h > 100000000)
    die("Неверный размер изображения");
  Image out = {w, h, 0, 0, alloc((size_t)w * h * 4)};
  return out;
}
static void image_free(Image *i) {
  free(i->p);
  memset(i, 0, sizeof(*i));
}
static void fill(Image *i, uint8_t r, uint8_t g, uint8_t b) {
  for (size_t n = 0; n < (size_t)i->w * i->h; n++) {
    i->p[n * 4] = r;
    i->p[n * 4 + 1] = g;
    i->p[n * 4 + 2] = b;
    i->p[n * 4 + 3] = 255;
  }
}
static inline void pixel(Image *out, int x, int y, const uint8_t *c, unsigned a,
                         int add) {
  if (x < 0 || y < 0 || x >= out->w || y >= out->h || !a)
    return;
  uint8_t *p = out->p + ((size_t)y * out->w + x) * 4;
  if (add) {
    for (int j = 0; j < 3; j++) {
      unsigned v = p[j] + c[j] * a / 255;
      p[j] = v > 255 ? 255 : (uint8_t)v;
    }
    if (p[3] < a)
      p[3] = (uint8_t)a;
  } else if (a == 255 || p[3] == 0) {
    p[0] = c[0];
    p[1] = c[1];
    p[2] = c[2];
    p[3] = (uint8_t)a;
  } else {
    unsigned da = p[3], alpha = a + da * (255 - a) / 255;
    for (int j = 0; j < 3; j++)
      p[j] =
          (uint8_t)((c[j] * a + p[j] * da * (255 - a) / 255) / MAX(alpha, 1));
    p[3] = (uint8_t)alpha;
  }
}
static void blit_area(Image *out, const Image *src, int x, int y, int sx,
                      int sy, int w, int h, unsigned alpha, int add,
                      const uint8_t *tint) {
  if (!src || !alpha)
    return;
  int x0 = MAX(MAX(0, -x), -sx), y0 = MAX(MAX(0, -y), -sy);
  int x1 = MIN(MIN(w, out->w - x), src->w - sx),
      y1 = MIN(MIN(h, out->h - y), src->h - sy);
  for (int yy = y0; yy < y1; yy++)
    for (int xx = x0; xx < x1; xx++) {
      const uint8_t *p = src->p + ((size_t)(sy + yy) * src->w + sx + xx) * 4;
      unsigned a = p[3] * alpha / 255;
      if (!a)
        continue;
      uint8_t c[3];
      for (int j = 0; j < 3; j++)
        c[j] = tint ? (uint8_t)(p[j] * tint[j] / 255) : p[j];
      pixel(out, x + xx, y + yy, c, a, add);
    }
}
static void blit(Image *out, const Image *src, int x, int y, unsigned alpha,
                 int add) {
  if (src)
    blit_area(out, src, x, y, 0, 0, src->w, src->h, alpha, add, NULL);
}
static void glyph(Image *out, Assets *a, uint8_t ch, double x, double y,
                  const uint8_t c[3], int size) {
  if (size > 22 || ch > 127)
    return;
  Image *g = a->glyphs[size][ch];
  if (g)
    blit_area(out, g, (int)x - 2, (int)y - 2, 0, 0, g->w, g->h, 255, 0, c);
}
static Image panel(Assets *a, const char *message) {
  int w = (int)ceil(strlen(message) * 7.3 + 32);
  Image p = image_new(w, 32);
  fill(&p, 3, 8, 18);
  double x = 16;
  const uint8_t color[3] = {173, 195, 209};
  for (const unsigned char *ch = (const unsigned char *)message; *ch; ch++) {
    glyph(&p, a, *ch, x, 8, color, 12);
    x += 12 * .60205;
  }
  return p;
}
static uint32_t get32(gzFile f) {
  uint8_t b[4];
  if (gzread(f, b, 4) != 4)
    die("Повреждён пакет ресурсов");
  return (uint32_t)b[0] | (uint32_t)b[1] << 8 | (uint32_t)b[2] << 16 |
         (uint32_t)b[3] << 24;
}
static uint16_t get16(gzFile f) {
  uint8_t b[2];
  if (gzread(f, b, 2) != 2)
    die("Повреждён пакет ресурсов");
  return (uint16_t)(b[0] | b[1] << 8);
}
static double get64f(gzFile f) {
  uint8_t b[8];
  if (gzread(f, b, 8) != 8)
    die("Повреждён пакет ресурсов");
  uint64_t n = 0;
  for (int j = 0; j < 8; j++)
    n |= (uint64_t)b[j] << (j * 8);
  double value;
  memcpy(&value, &n, 8);
  return value;
}
static void assets_load(Assets *a, const char *path) {
  gzFile f = gzopen(path, "rb");
  if (!f) {
    fprintf(stderr, "Ресурсы не найдены: %s\n", path);
    exit(1);
  }
  char magic[8];
  if (gzread(f, magic, 8) != 8 || memcmp(magic, "WNPK0001", 8))
    die("Неверный формат пакета");
  uint32_t count = get32(f);
  if (count > 4096)
    die("Слишком много ресурсов");
  a->image_count = count;
  a->images = alloc(count * sizeof(Image));
  for (uint32_t i = 0; i < count; i++) {
    uint16_t len = get16(f);
    if (len > 199)
      die("Неверное имя ресурса");
    char name[200];
    if (gzread(f, name, len) != len)
      die("Повреждён пакет ресурсов");
    name[len] = 0;
    int w = (int)get32(f), h = (int)get32(f), x = (int32_t)get32(f),
        y = (int32_t)get32(f);
    if (w > W + 100 || h > H + 100)
      die("Неверный размер ресурса");
    Image *p = &a->images[i];
    *p = image_new(w, h);
    p->x = x;
    p->y = y;
    size_t bytes = (size_t)w * h * 4;
    if (gzread(f, p->p, (unsigned)bytes) != (int)bytes)
      die("Обрезанный ресурс");
    int n, c, s, l;
    if (!strcmp(name, "background"))
      a->background = p;
    else if (!strcmp(name, "ambient"))
      a->ambient = p;
    else if (!strcmp(name, "tree"))
      a->tree = p;
    else if (!strcmp(name, "decorations"))
      a->decorations = p;
    else if (!strcmp(name, "tree_glow"))
      a->tree_glow = p;
    else if (sscanf(name, "foliage/%d", &n) == 1 && n >= 0 && n < 128) {
      a->foliage[n] = p;
      a->foliage_count = MAX(a->foliage_count, n + 1);
    } else if (sscanf(name, "gift/%d", &n) == 1 && n >= 0 && n < 6)
      a->gifts[n] = p;
    else if (sscanf(name, "star/%d", &n) == 1 && n >= 0 && n < 48)
      a->stars[n] = p;
    else if (sscanf(name, "lamp/%d/%d", &c, &l) == 2 && c >= 0 && c < 3 &&
             l >= 0 && l < 8)
      a->lamps[c][l] = p;
    else if (sscanf(name, "spark/%d/%d/%d", &c, &s, &l) == 3 && c >= 0 &&
             c < 4 && s >= 0 && s < 4 && l >= 0 && l < 16)
      a->sparks[c][s][l] = p;
    else if (sscanf(name, "flash/%d/%d", &c, &l) == 2 && c >= 0 && c < 4 &&
             l >= 0 && l < 9)
      a->flashes[c][l] = p;
    else if (sscanf(name, "rocket/%d", &c) == 1 && c >= 0 && c < 4)
      a->rockets[c] = p;
    else if (sscanf(name, "glyph/%d/%d", &s, &c) == 2 && s >= 0 && s < 23 &&
             c >= 0 && c < 128)
      a->glyphs[s][c] = p;
  }
  a->lamp_count = (int)get32(f);
  if (a->lamp_count > 10000)
    die("Неверное число огней");
  a->lamp_data = alloc((size_t)a->lamp_count * sizeof(Lamp));
  for (int i = 0; i < a->lamp_count; i++) {
    Lamp *l = &a->lamp_data[i];
    l->x = get64f(f);
    l->y = get64f(f);
    l->phase = get64f(f);
    l->color = (int)get32(f);
    l->front = (int)get32(f);
    if (l->color < 0 || l->color > 2)
      die("Неверный цвет огня");
  }
  gzclose(f);
  if (!a->background || !a->ambient || !a->tree || !a->decorations ||
      !a->tree_glow)
    die("Пакет неполон");
  for (int i = 0; i < 6; i++)
    if (!a->gifts[i])
      die("Отсутствует подарок");
  for (int i = 0; i < 48; i++)
    if (!a->stars[i])
      die("Отсутствует кадр звезды");
}
static void assets_free(Assets *a) {
  for (size_t i = 0; i < a->image_count; i++)
    image_free(&a->images[i]);
  free(a->images);
  free(a->lamp_data);
}
static void scene_init(Scene *s, uint64_t seed, int reduced) {
  memset(s, 0, sizeof(*s));
  s->rng.state = seed + UINT64_C(0x9e3779b97f4a7c15);
  s->snow_level = 1;
  s->firework_level = 2;
  s->reduced = reduced;
  s->auto_fireworks = !reduced;
  s->next_firework = 5.4;
  s->side = -1;
  for (int i = 0; i < SNOW_COUNT; i++) {
    Snow *f = &s->snow[i];
    double d = unit(&s->rng);
    f->depth = d < .43 ? 0 : d < .83 ? 1 : 2;
    f->x = range(&s->rng, -30, W + 30);
    f->y = range(&s->rng, 0, H);
    f->speed = range(&s->rng, 18, 34) * (1 + f->depth * .75);
    f->phase = range(&s->rng, 0, TAU);
    f->ch = (uint8_t)"..+*"[integer(&s->rng, 0, 4)];
  }
  for (int i = 0; i < POOL_COUNT; i++) {
    Firework *f = &s->fireworks[i];
    f->color = i / 3;
    f->age = 5;
    f->speed = 1;
    for (int j = 0; j < SPARK_COUNT; j++) {
      Spark *p = &f->sparks[j];
      double angle = range(&s->rng, 0, TAU), z = range(&s->rng, -1, 1),
             speed = range(&s->rng, 260, 340) * sqrt(1 - z * z);
      if (unit(&s->rng) < .16)
        speed *= range(&s->rng, .3, .75);
      double v = unit(&s->rng);
      p->style = v < .46 ? 0 : v < .73 ? 1 : v < .88 ? 2 : 3;
      p->vx = cos(angle) * speed;
      p->vy = sin(angle) * speed;
      p->life = range(&s->rng, 1.55, 3.8);
      p->phase = range(&s->rng, 0, TAU);
      p->rate = range(&s->rng, 10, 25);
      p->intensity = range(&s->rng, .75, 1);
    }
  }
}
static void restart(Scene *s) {
  s->time = 0;
  s->next_firework = 5.4;
  s->side = -1;
  for (int i = 0; i < POOL_COUNT; i++)
    s->fireworks[i].active = 0;
  for (int i = 0; i < SNOW_COUNT; i++) {
    s->snow[i].x = range(&s->rng, -30, W + 30);
    s->snow[i].y = range(&s->rng, 0, H);
  }
}
static void toggle(Scene *s) {
  s->auto_fireworks = !s->auto_fireworks;
  if (s->auto_fireworks)
    s->next_firework = s->time;
}
static void burst(Scene *s, int manual, double x, double y, int launch) {
  if (!manual) {
    x = CX + s->side * range(&s->rng, 365, 440);
    s->side *= -1;
    y = range(&s->rng, 230, 400);
  }
  int color = integer(&s->rng, 0, 4), index = -1;
  for (int i = 0; i < POOL_COUNT; i++)
    if (s->fireworks[i].color == color && !s->fireworks[i].active) {
      index = i;
      break;
    }
  if (index < 0) {
    double age = -1e9;
    for (int i = 0; i < POOL_COUNT; i++)
      if (s->fireworks[i].color == color && s->fireworks[i].age >= age) {
        age = s->fireworks[i].age;
        index = i;
      }
  }
  Firework *f = &s->fireworks[index];
  f->active = 1;
  f->x = x;
  f->y = y;
  f->age = launch ? -.7 : 0;
  f->rotation = range(&s->rng, 0, TAU);
  f->speed = range(&s->rng, .83, 1.13);
}
static void update(Scene *s, double dt) {
  s->time += dt;
  if (!s->reduced) {
    double wind = 11 + sin(s->time * .17) * 15;
    for (int i = 0; i < SNOW_COUNT; i++) {
      Snow *f = &s->snow[i];
      f->y += f->speed * dt;
      f->x += (wind + sin(s->time * .65 + f->phase) * 12) * dt *
              (1 + f->depth * .35);
      if (f->y > H + 15)
        f->y = -15;
      f->x = fmod(f->x + 30, W + 60);
      if (f->x < 0)
        f->x += W + 60;
      f->x -= 30;
    }
  }
  if (s->auto_fireworks && s->time >= s->next_firework) {
    burst(s, 0, 0, 0, 1);
    int finale = (uint64_t)s->time % 34 >= 27;
    double interval =
        range(&s->rng, 1.35, 1.85) / (.65 + s->firework_level * .35);
    s->next_firework = s->time + interval * (finale ? .6 : 1);
  }
  for (int i = 0; i < POOL_COUNT; i++) {
    Firework *f = &s->fireworks[i];
    if (f->active) {
      f->age += dt;
      if (f->age >= 4)
        f->active = 0;
    }
  }
}
static void motion(double t, double *travel, double *fall) {
  *travel = (1 - exp(-.85 * t)) / .85;
  *fall = 78 / .85 * (t - *travel);
}
static void draw_firework(Image *out, Assets *a, Firework *f) {
  if (!f->active)
    return;
  double age = f->age;
  if (age < 0) {
    double y = f->y + pow(-age / .7, 1.5) * (H - f->y);
    blit(out, a->rockets[f->color], (int)f->x - 18, (int)y - 18, 255, 1);
    return;
  }
  if (age < .25) {
    int level = (int)clamp(round((1 - age * 4) * 8), 0, 8);
    blit(out, a->flashes[f->color][level], (int)f->x - 80, (int)f->y - 80, 255,
         1);
  }
  double t[3] = {age, MAX(0, age - .045), MAX(0, age - .10)}, travel[3],
         fall[3];
  for (int i = 0; i < 3; i++)
    motion(t[i], &travel[i], &fall[i]);
  double c = cos(f->rotation) * f->speed, sinr = sin(f->rotation) * f->speed;
  for (int j = 0; j < SPARK_COUNT; j++) {
    Spark *p = &f->sparks[j];
    if (age >= p->life)
      continue;
    double dx = p->vx * c - p->vy * sinr, dy = p->vx * sinr + p->vy * c,
           fade = pow(MIN(1, ((p->life - age) / p->life) * 2.1), .7),
           flicker = .82 + .18 * sin(p->phase + age * p->rate);
    int level = (int)clamp(15 * fade * p->intensity * flicker, 1, 15);
    for (int i = 0; i < 3; i++) {
      int l = i == 0 ? level : i == 1 ? (int)(level * .55) : (int)(level * .23);
      if (!l)
        continue;
      blit(out, a->sparks[f->color][i == 0 ? p->style : 0][l],
           (int)(f->x + dx * travel[i] - 7),
           (int)(f->y + dy * travel[i] + fall[i] - 7), 255, 1);
    }
  }
}
static int sway(Scene *s, double y) {
  double u = clamp((y - TOP) / (BASE - TOP), 0, 1);
  return (int)round(sin(s->time * .8 + u * 2.2) * (1 - u) * 3);
}
static void draw_snow(Image *out, Assets *a, Scene *s, int depth) {
  static const uint8_t colors[3][3] = {
      {94, 133, 167}, {181, 208, 228}, {245, 252, 255}};
  int count = 0;
  for (int i = 0; i < SNOW_COUNT; i++)
    if (s->snow[i].depth == depth)
      count++;
  count = (int)(count * MIN(1, s->snow_level * .45));
  int variant = (int)clamp((s->snow_level - 1) * 1.6, 0, 2);
  int sizes[3] = {12, 17, 22}, size = depth == 2   ? sizes[variant]
                                      : depth == 0 ? 8
                                                   : 10;
  for (int i = 0, n = 0; i < SNOW_COUNT && n < count; i++) {
    Snow *f = &s->snow[i];
    if (f->depth != depth)
      continue;
    n++;
    glyph(out, a, f->ch, f->x, f->y, colors[depth], size);
  }
}
static void draw(Image *out, Assets *a, Scene *s) {
  int ready = s->time >= 5.2 || s->reduced;
  memcpy(out->p, ready ? a->ambient->p : a->background->p, (size_t)W * H * 4);
  draw_snow(out, a, s, 0);
  for (int i = 0; i < POOL_COUNT; i++)
    draw_firework(out, a, &s->fireworks[i]);
  double reveal = s->reduced ? 1 : ease(s->time / 2.4);
  int cutoff = (int)(BASE - (BASE - TOP + 8) * reveal);
  if (ready) {
    for (int i = 0; i < a->foliage_count; i++) {
      Image *p = a->foliage[i];
      blit(out, p, p->x + sway(s, p->y + 8), p->y, 255, 0);
    }
  } else {
    blit_area(out, a->tree_glow, 0, cutoff, 0, cutoff, W, H - cutoff, 255, 1,
              NULL);
    blit_area(out, a->tree, 0, cutoff, 0, cutoff, W, H - cutoff, 255, 0, NULL);
    if (s->time > 1.4) {
      int height = (int)round(ease((s->time - 1.4) / 2) * (BASE - TOP + 50));
      blit_area(out, a->decorations, 0, (int)TOP - 20, 0, (int)TOP - 20, W,
                height, 255, 0, NULL);
    }
    for (int i = 0; i < 6; i++) {
      Image *p = a->gifts[i];
      double progress = ease((s->time - 2.3 - i * .36) / .65);
      if (progress > 0)
        blit(out, p, p->x, p->y + (int)round((1 - progress) * 25),
             (unsigned)round(progress * 255), 0);
    }
  }
  for (int i = 0; i < a->lamp_count; i++) {
    Lamp *l = &a->lamp_data[i];
    if (l->y < cutoff || !l->front)
      continue;
    double pulse = sin(s->time * 2.2 + l->phase) * .5 + .5;
    int level = MIN(7, (int)(pulse * 8));
    blit(out, a->lamps[l->color][level],
         (int)l->x - 17 + (ready ? sway(s, l->y) : 0), (int)l->y - 17, 255, 1);
  }
  if (s->time > 4.4 || s->reduced)
    blit(out, a->stars[(int)(s->time * 20) % 48], (int)CX - 90 + sway(s, TOP),
         (int)TOP - 104, 255, 1);
  if (ready)
    for (int i = 0; i < 6; i++) {
      Image *g = a->gifts[i];
      blit(out, g, g->x, g->y, 255, 0);
    }
  draw_snow(out, a, s, 1);
  draw_snow(out, a, s, 2);
}
static void samples_push(Samples *s, double frame, double render,
                         double present) {
  if (s->n == s->cap) {
    size_t cap = s->cap ? s->cap * 2 : 4096;
    double *f = realloc(s->frame, cap * sizeof(double)),
           *r = realloc(s->render, cap * sizeof(double)),
           *p = realloc(s->present, cap * sizeof(double));
    if (!f || !r || !p)
      die("Недостаточно памяти для измерений");
    s->frame = f;
    s->render = r;
    s->present = p;
    s->cap = cap;
  }
  s->frame[s->n] = frame;
  s->render[s->n] = render;
  s->present[s->n] = present;
  s->n++;
}
static int compare_double(const void *a, const void *b) {
  double x = *(const double *)a, y = *(const double *)b;
  return (x > y) - (x < y);
}
static void summary(const double *values, size_t n) {
  double *v = alloc(n * sizeof(double));
  memcpy(v, values, n * sizeof(double));
  qsort(v, n, sizeof(double), compare_double);
  size_t over33 = 0, over50 = 0;
  for (size_t i = 0; i < n; i++) {
    over33 += values[i] > 1000. / 30;
    over50 += values[i] > 50;
  }
  printf("{\"median_ms\":%.9f,\"p95_ms\":%.9f,\"p99_ms\":%.9f,\"max_ms\":%.9f,"
         "\"over_33ms\":%zu,\"over_50ms\":%zu}",
         v[(size_t)round((n - 1) * .5)], v[(size_t)round((n - 1) * .95)],
         v[(size_t)round((n - 1) * .99)], v[n - 1], over33, over50);
  free(v);
}
static void mkdir_parents(const char *path) {
  char *p = strdup(path);
  if (!p)
    die("Недостаточно памяти");
  for (char *s = p + 1; *s; s++)
    if (*s == '/') {
      *s = 0;
      if (mkdir(p, 0755) && errno != EEXIST)
        die("Не удалось создать папку");
      *s = '/';
    }
  free(p);
}
static void trace_write(const char *path, const Samples *s) {
  mkdir_parents(path);
  FILE *f = fopen(path, "w");
  if (!f)
    die("Не удалось записать trace");
  fprintf(f, "frame,elapsed_s,frame_ms,render_ms,present_ms\n");
  double elapsed = 0;
  for (size_t i = 0; i < s->n; i++) {
    elapsed += s->frame[i] / 1000;
    fprintf(f, "%zu,%.9f,%.9f,%.9f,%.9f\n", i, elapsed, s->frame[i],
            s->render[i], s->present[i]);
  }
  if (fclose(f))
    die("Ошибка записи trace");
}
static Image resized(const Image *src, int w, int h) {
  Image out = image_new(w, h);
  for (int y = 0; y < h; y++) {
    double fy = MAX(0, (y + .5) * src->h / h - .5);
    int y0 = (int)fy;
    double dy = fy - y0;
    for (int x = 0; x < w; x++) {
      double fx = MAX(0, (x + .5) * src->w / w - .5);
      int x0 = (int)fx;
      double dx = fx - x0;
      for (int j = 0; j < 4; j++) {
        double p00 = src->p[((size_t)MIN(y0, src->h - 1) * src->w +
                             MIN(x0, src->w - 1)) *
                                4 +
                            j],
               p10 = src->p[((size_t)MIN(y0, src->h - 1) * src->w +
                             MIN(x0 + 1, src->w - 1)) *
                                4 +
                            j],
               p01 = src->p[((size_t)MIN(y0 + 1, src->h - 1) * src->w +
                             MIN(x0, src->w - 1)) *
                                4 +
                            j],
               p11 = src->p[((size_t)MIN(y0 + 1, src->h - 1) * src->w +
                             MIN(x0 + 1, src->w - 1)) *
                                4 +
                            j];
        out.p[((size_t)y * w + x) * 4 + j] =
            (uint8_t)round((p00 * (1 - dx) + p10 * dx) * (1 - dy) +
                           (p01 * (1 - dx) + p11 * dx) * dy);
      }
    }
  }
  return out;
}
static void screenshot(const Image *src, const char *path, int w, int h) {
  const Image *image = src;
  Image scaled = {0}, out = {0};
  if (w != W || h != H) {
    double factor = MIN(w / (double)W, h / (double)H);
    int ww = (int)round(W * factor), hh = (int)round(H * factor);
    scaled = resized(src, ww, hh);
    out = image_new(w, h);
    fill(&out, 2, 5, 11);
    blit(&out, &scaled, (w - ww) / 2, (h - hh) / 2, 255, 0);
    image = &out;
  }
  mkdir_parents(path);
  png_image png;
  memset(&png, 0, sizeof(png));
  png.version = PNG_IMAGE_VERSION;
  png.width = (png_uint_32)image->w;
  png.height = (png_uint_32)image->h;
  png.format = PNG_FORMAT_RGBA;
  if (!png_image_write_to_file(&png, path, 0, image->p, 0, NULL))
    die(png.message);
  png_image_free(&png);
  if (out.p)
    image_free(&out);
  if (scaled.p)
    image_free(&scaled);
  fprintf(stderr, "Сохранено: %s\n", path);
}
static double parse_number(const char *s, const char *key) {
  char *end;
  errno = 0;
  double value = strtod(s, &end);
  if (errno || !s[0] || *end || !isfinite(value)) {
    fprintf(stderr, "Некорректное значение %s: %s\n", key, s);
    exit(1);
  }
  return value;
}
static uint64_t parse_integer(const char *s, const char *key) {
  if (*s == '-')
    die("Требуется неотрицательное целое");
  char *end;
  errno = 0;
  unsigned long long n = strtoull(s, &end, 10);
  if (errno || !s[0] || *end) {
    fprintf(stderr, "Некорректное значение %s: %s\n", key, s);
    exit(1);
  }
  return (uint64_t)n;
}
static void help(void) {
  puts("Winter Night — C\n\n--size WxH (1280x960) --fullscreen --software "
       "--headless\n--seed N --frames N --snow 0..2.5 --fireworks "
       "1..5\n--reduced-motion --benchmark SECONDS --trace CSV\n--fps N (по "
       "умолчанию без лимита и VSync) --display N\n--benchmark-lock "
       "--screenshot PNG --assets PACK --self-test\n\nКлавиши: A авто; [] "
       "частота; клик салют; +/- снег; Ctrl/Cmd +/- размер; Ctrl/Cmd 0 сброс; "
       "F полный экран; R повтор; SPACE пауза; H помощь; ESC выход.");
}
static Options options(int argc, char **argv) {
  Options o = {
      .w = W, .h = H, .seed = 12, .snow = 1, .fireworks = 2, .display = -1};
  for (int i = 1; i < argc; i++) {
    const char *key = argv[i];
    if (!strcmp(key, "--help") || !strcmp(key, "-h")) {
      help();
      exit(0);
    }
    if (!strcmp(key, "--fullscreen")) {
      o.fullscreen = 1;
      continue;
    }
    if (!strcmp(key, "--software")) {
      o.software = 1;
      continue;
    }
    if (!strcmp(key, "--headless")) {
      o.headless = 1;
      continue;
    }
    if (!strcmp(key, "--reduced-motion")) {
      o.reduced = 1;
      continue;
    }
    if (!strcmp(key, "--benchmark-lock")) {
      o.lock = 1;
      continue;
    }
    if (!strcmp(key, "--self-test")) {
      o.self_test = 1;
      continue;
    }
    if (++i >= argc)
      die("Не задано значение параметра");
    const char *v = argv[i];
    if (!strcmp(key, "--size")) {
      char tail;
      if (sscanf(v, "%dx%d%c", &o.w, &o.h, &tail) != 2 || o.w < 480 ||
          o.h < 320 || o.w > 7680 || o.h > 4320)
        die("Размер должен быть от 480x320 до 7680x4320");
    } else if (!strcmp(key, "--seed"))
      o.seed = parse_integer(v, key);
    else if (!strcmp(key, "--frames")) {
      o.frames = parse_integer(v, key);
      if (!o.frames)
        die("--frames должен быть положительным");
    } else if (!strcmp(key, "--benchmark")) {
      o.benchmark = parse_number(v, key);
      if (o.benchmark <= 0)
        die("--benchmark должен быть положительным");
    } else if (!strcmp(key, "--fps")) {
      o.fps = parse_number(v, key);
      if (o.fps <= 0)
        die("--fps должен быть положительным");
    } else if (!strcmp(key, "--snow")) {
      o.snow = parse_number(v, key);
      if (o.snow < 0 || o.snow > 2.5)
        die("--snow должен быть от 0 до 2.5");
    } else if (!strcmp(key, "--fireworks")) {
      uint64_t n = parse_integer(v, key);
      if (n < 1 || n > 5)
        die("--fireworks должен быть от 1 до 5");
      o.fireworks = (int)n;
    } else if (!strcmp(key, "--display")) {
      uint64_t n = parse_integer(v, key);
      if (n > 1000)
        die("Неверный номер экрана");
      o.display = (int)n;
    } else if (!strcmp(key, "--trace"))
      o.trace = v;
    else if (!strcmp(key, "--screenshot"))
      o.screenshot = v;
    else if (!strcmp(key, "--assets"))
      o.assets = v;
    else {
      fprintf(stderr, "Неизвестный параметр: %s\n", key);
      exit(1);
    }
  }
  if (o.trace && !o.benchmark)
    die("--trace требует --benchmark");
  if (o.headless && !o.frames && !o.benchmark)
    o.frames = 360;
  return o;
}
static int active_count(Scene *s) {
  int n = 0;
  for (int i = 0; i < POOL_COUNT; i++)
    n += s->fireworks[i].active;
  return n;
}
static void self_test(void) {
  Rng r1 = {42 + UINT64_C(0x9e3779b97f4a7c15)}, r2 = r1;
  for (int i = 0; i < 128; i++)
    CHECK(next_rng(&r1) == next_rng(&r2));
  Scene *s = alloc(sizeof(*s));
  scene_init(s, 12, 0);
  toggle(s);
  for (int i = 0; i < 600; i++)
    update(s, 1. / 60);
  CHECK(active_count(s) == 0);
  burst(s, 1, 200, 200, 0);
  CHECK(active_count(s) == 1);
  update(s, 5);
  CHECK(active_count(s) == 0);
  toggle(s);
  update(s, .01);
  CHECK(active_count(s) == 1);
  toggle(s);
  CHECK(active_count(s) == 1);
  s->snow_level = 2.5;
  s->firework_level = 5;
  restart(s);
  CHECK(s->snow_level == 2.5 && s->firework_level == 5 && !s->auto_fireworks &&
        active_count(s) == 0);
  toggle(s);
  for (int i = 0; i < 7200; i++)
    update(s, 1. / 60);
  for (int i = 0; i < SNOW_COUNT; i++) {
    CHECK(s->snow[i].x >= -30 && s->snow[i].x < W + 30 && s->snow[i].y >= -15 &&
          s->snow[i].y <= H + 15);
  }
  CHECK(active_count(s) <= 12);
  double t1, y1, t2, y2;
  motion(.25, &t1, &y1);
  motion(1.35, &t2, &y2);
  CHECK(t2 > 2 * t1 && y2 > y1 + 25);
  scene_init(s, 4, 1);
  double x = s->snow[0].x, y = s->snow[0].y;
  update(s, 30);
  CHECK(s->snow[0].x == x && s->snow[0].y == y && active_count(s) == 0);
  CHECK(ease((2 - 2.3) / .65) == 0 &&
        ease((3 - 2.3) / .65) > ease((3 - 2.3 - 5 * .36) / .65));
  free(s);
  puts("OK: 7 checks (auto/manual, replay, bounds/pool, gravity, reduced "
       "motion, gift sequence, RNG determinism)");
}
static char *asset_path(const char *exe) {
  const char *env = getenv("WINTER_ASSETS");
  if (env && *env)
    return strdup(env);
  char resolved[4096];
  if (realpath(exe, resolved)) {
    char *last = strrchr(resolved, '/');
    if (last) {
      *last = 0;
      size_t n = strlen(resolved) + 40;
      char *out = alloc(n);
      snprintf(out, n, "%s/../assets/scene.pack.gz", resolved);
      if (access(out, R_OK) == 0)
        return out;
      free(out);
    }
  }
  if (access("assets/scene.pack.gz", R_OK) == 0)
    return strdup("assets/scene.pack.gz");
  return strdup("c/assets/scene.pack.gz");
}
int main(int argc, char **argv) {
  Options o = options(argc, argv);
  if (o.self_test) {
    self_test();
    return 0;
  }
  WnNative *native = NULL;
  if (!o.headless) {
    native = wn_open(o.w, o.h, o.fullscreen, o.software, o.display,
                     "Winter Night · ASCII Christmas · C");
    if (!native)
      die(wn_error());
  }
  Assets a = {0};
  char *default_path = asset_path(argv[0]);
  assets_load(&a, o.assets ? o.assets : default_path);
  free(default_path);
  Scene *s = alloc(sizeof(*s));
  scene_init(s, o.seed, o.reduced);
  s->snow_level = round(o.snow * 4) / 4;
  s->firework_level = o.fireworks;
  Image frame = image_new(W, H);
  Image help_panel = panel(&a, "SPACE pause / click burst / A auto / [] bursts "
                               "/ +/- snow / Ctrl/Cmd +/- size / Ctrl/Cmd 0 "
                               "reset / F full / R replay / H help / ESC"),
        pause_panel = panel(
            &a, "PAUSED / SPACE resume / A auto fireworks / H help / ESC exit"),
        status = {0};
  double status_until = 0;
  int paused = 0, show_help = 0, running = 1;
  uint64_t frames = 0;
  Samples samples = {0};
  double start = now(), previous = start, deadline = start;
  while (running) {
    if (o.fps && !o.frames) {
      deadline += 1 / o.fps;
      double t = now();
      if (deadline > t)
        sleep_seconds(deadline - t);
      else if (t - deadline > 1 / o.fps)
        deadline = t;
    }
    double current = now(), elapsed = current - previous;
    previous = current;
    double dt = o.frames ? 1. / 60 : MIN(.1, elapsed);
    double render_start = now();
    WnEvent event;
    if (native)
      while (wn_poll(native, &event)) {
        if (event.type == WN_QUIT) {
          running = 0;
          break;
        }
        if (event.type == WN_KEY) {
          int key = event.key;
          if (key == WN_ESCAPE) {
            running = 0;
            break;
          }
          if (o.lock)
            continue;
          if (event.repeat &&
              (key == WN_A || key == WN_H || key == WN_F || key == WN_R))
            continue;
          char message[256] = {0};
          if (event.modifier &&
              (key == WN_PLUS || key == WN_MINUS || key == WN_ZERO)) {
            if (wn_resize(native, key == WN_PLUS ? 1.15 : 1 / 1.15,
                          key == WN_ZERO) < 0)
              die(wn_error());
            int w, h;
            wn_size(native, &w, &h);
            snprintf(message, sizeof(message),
                     "WINDOW %d x %d / Ctrl/Cmd +/- size / Ctrl/Cmd 0 reset", w,
                     h);
          } else if (key == WN_SPACE)
            paused = !paused;
          else if (key == WN_H)
            show_help = !show_help;
          else if (key == WN_R)
            restart(s);
          else if (key == WN_A) {
            toggle(s);
            snprintf(message, sizeof(message),
                     "A / AUTO FIREWORKS %s / click to launch",
                     s->auto_fireworks ? "ON" : "OFF");
          } else if (key == WN_F) {
            if (wn_fullscreen(native) < 0)
              die(wn_error());
          } else if (key == WN_PLUS || key == WN_MINUS) {
            s->snow_level =
                clamp(s->snow_level + (key == WN_PLUS ? .25 : -.25), 0, 2.5);
            snprintf(message, sizeof(message),
                     "SNOW %d/10 / +/- change / larger flakes at high levels",
                     (int)(s->snow_level * 4));
          } else if (key == WN_LEFT || key == WN_RIGHT) {
            s->firework_level = (int)clamp(
                s->firework_level + (key == WN_RIGHT ? 1 : -1), 1, 5);
            snprintf(message, sizeof(message),
                     "FIREWORKS %d/5 / [ less / ] more / A auto",
                     s->firework_level);
          }
          if (message[0]) {
            if (status.p)
              image_free(&status);
            status = panel(&a, message);
            status_until = now() + 2.5;
          }
        } else if (event.type == WN_CLICK && !paused && !o.lock) {
          double x, y;
          if (wn_scene_point(native, event.x, event.y, &x, &y))
            burst(s, 1, x, y, 0);
        }
      }
    if (!running)
      break;
    if (!paused)
      update(s, dt);
    draw(&frame, &a, s);
    Image *overlay = paused                             ? &pause_panel
                     : show_help                        ? &help_panel
                     : status.p && now() < status_until ? &status
                                                        : NULL;
    if (overlay)
      blit(&frame, overlay, (W - overlay->w) / 2, H - 48, 235, 0);
    double present_start = now();
    if (native && wn_present(native, frame.p) < 0)
      die(wn_error());
    double finish = now();
    frames++;
    if (o.benchmark)
      samples_push(&samples, elapsed * 1000,
                   (present_start - render_start) * 1000,
                   (finish - present_start) * 1000);
    if ((o.frames && frames >= o.frames) ||
        (o.benchmark && finish - start >= o.benchmark))
      break;
  }
  double seconds = now() - start;
  if (o.benchmark && samples.n) {
    int ww = o.w, hh = o.h, wx = 0, wy = 0;
    if (native) {
      wn_size(native, &ww, &hh);
      wn_position(native, &wx, &wy);
    }
    printf("{\"edition\":\"c\",\"backend\":\"%s\",\"fps_limit\":",
           native ? wn_backend(native) : "headless");
    if (o.fps)
      printf("%.9f", o.fps);
    else
      printf("null");
    printf(",\"vsync\":%s,\"sdl_version\":\"%s\",\"seconds\":%.9f,\"frames\":"
           "%" PRIu64 ",\"fps\":%.9f,\"scene_size\":[1280,960],\"window_size\":"
                      "[%d,%d],\"window_position\":[%d,%d],\"startup_display\":"
                      "%d,\"snow\":%.2f,\"firework_level\":%d,\"frame\":",
           native && wn_vsync(native) ? "true" : "false", wn_sdl_version(),
           seconds, frames, frames / seconds, ww, hh, wx, wy,
           native ? wn_display(native) : -1, s->snow_level, s->firework_level);
    summary(samples.frame, samples.n);
    printf(",\"render\":");
    summary(samples.render, samples.n);
    printf(",\"present\":");
    summary(samples.present, samples.n);
    puts("}");
  }
  if (o.trace)
    trace_write(o.trace, &samples);
  if (o.screenshot) {
    int w = o.w, h = o.h;
    if (native)
      wn_size(native, &w, &h);
    screenshot(&frame, o.screenshot, w, h);
  }
  free(samples.frame);
  free(samples.render);
  free(samples.present);
  if (status.p)
    image_free(&status);
  image_free(&help_panel);
  image_free(&pause_panel);
  image_free(&frame);
  assets_free(&a);
  free(s);
  wn_close(native);
  return 0;
}
