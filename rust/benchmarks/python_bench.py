"""Runtime instrumentation only: never rewrites the original Python program."""
import csv
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'
import christmas as app

args = sys.argv[1:]
trace = Path(args.pop(args.index('--trace') + 1))
args.remove('--trace')
display_index = int(args.pop(args.index('--display-index') + 1))
args.remove('--display-index')

# The application uses perf_counter for dt. Clock.tick is only a pacing gate.
class UncappedClock:
    def tick(self, fps=0):
        return 0
app.pg.time.Clock = UncappedClock

import pygame._sdl2.video as video
native_renderer = video.Renderer
def uncapped_renderer(*args, **kwargs):
    kwargs['vsync'] = False
    return native_renderer(*args, **kwargs)
video.Renderer = uncapped_renderer

# Select the same display for both implementations and freeze workload controls.
app.startup_display = lambda rect: (display_index, app.display_usable_bounds(display_index=display_index))
get_events = app.pg.event.get
focus_lost = 0
def locked_events(*args, **kwargs):
    global focus_lost
    events = get_events(*args, **kwargs)
    if not events:
        return events
    focus_lost += sum(e.type == app.pg.WINDOWFOCUSLOST for e in events)
    return [e for e in events if e.type not in (app.pg.KEYDOWN, app.pg.KEYUP, app.pg.MOUSEBUTTONDOWN)
            or (e.type == app.pg.KEYDOWN and e.key == app.pg.K_ESCAPE)]
app.pg.event.get = locked_events

samples = []
summary = app.timing_summary
def capture(values):
    samples.append(list(values))
    return summary(values)
app.timing_summary = capture
sys.argv = [str(ROOT / 'christmas.py'), *args]
app.main()
if len(samples) != 3:
    raise SystemExit('Expected frame/render/present timing arrays')
trace.parent.mkdir(parents=True, exist_ok=True)
with trace.open('w', newline='') as handle:
    writer = csv.writer(handle)
    writer.writerow(['frame', 'elapsed_s', 'frame_ms', 'render_ms', 'present_ms'])
    elapsed = 0.0
    for i, (frame, render, present) in enumerate(zip(*samples)):
        elapsed += frame / 1000
        writer.writerow([i, elapsed, frame, render, present])
trace.with_suffix('.meta.json').write_text(json.dumps({
    'fps_limit': None, 'vsync': False, 'focus_lost_events': focus_lost,
    'python': sys.version, 'pygame': app.pg.version.ver,
    'sdl_version': list(app.pg.get_sdl_version()),
    'original_source_modified': False,
}, indent=2) + '\n')
