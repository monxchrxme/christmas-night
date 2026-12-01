"""Render standalone PNG/SVG figures and a report from the measured CSV files."""
import csv
import json
import os
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
os.environ.setdefault('MPLCONFIGDIR', str(HERE / '.mpl-cache'))
os.environ.setdefault('XDG_CACHE_HOME', str(HERE / '.mpl-cache'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter
import numpy as np

OUT = HERE / (sys.argv[1] if len(sys.argv) > 1 else 'comparison-four')
manifest = json.loads((OUT / 'manifest.json').read_text())
if manifest.get('complete') is False:
    raise RuntimeError('The benchmark is incomplete; do not build a final comparison yet')
NAMES = {'python': 'Python / Pygame', 'rust': 'Rust / SDL2', 'c': 'C / SDL2', 'go': 'Go / SDL2'}
SHORT = {'python': 'Python', 'rust': 'Rust', 'c': 'C', 'go': 'Go'}
COLORS = {'python': '#3976c4', 'rust': '#d5683b', 'c': '#7a52a1', 'go': '#168a90'}
native = {r['language']: r for r in manifest['results'] if r['mode'] == 'native'}
languages = [lang for lang in NAMES if lang in native]
if 'python' not in languages:
    raise RuntimeError('The report needs the Python baseline')
if len({tuple(native[lang]['window_size']) for lang in languages}) != 1:
    raise RuntimeError('Native output sizes differ; the FPS comparison is invalid')
for lang in languages:
    if native[lang].get('vsync') or native[lang].get('fps_limit') is not None:
        raise RuntimeError(f'{lang}: a frame cap or VSync was active')
seconds = manifest['native_seconds']
frames = manifest['offscreen_frames']
if seconds <= 6 or frames <= 360:
    raise RuntimeError('Use more than 6 seconds / 360 frames to exclude the intro consistently')

plt.rcParams.update({
    'font.family': 'DejaVu Sans', 'font.size': 10,
    'axes.spines.top': False, 'axes.spines.right': False,
    'axes.titleweight': 'bold', 'axes.titlepad': 12,
    'axes.labelcolor': '#334155', 'text.color': '#142a40',
    'axes.edgecolor': '#b2bfca', 'xtick.color': '#526477', 'ytick.color': '#526477',
    'figure.facecolor': 'white', 'savefig.facecolor': 'white',
    'grid.color': '#e3e9ee', 'grid.linewidth': 0.7,
})


def load(result):
    with (OUT / result['trace']).open() as file:
        rows = list(csv.DictReader(file))
    if not rows:
        raise RuntimeError(f'Empty timing file: {result["trace"]}')
    return {key: np.array([float(row[key]) for row in rows]) for key in rows[0]}


def save(fig, name):
    for suffix in ('png', 'svg'):
        fig.savefig(OUT / f'{name}.{suffix}', dpi=170, bbox_inches='tight', pad_inches=0.2)
    plt.close(fig)


def sdl_version(result):
    if result.get('sdl_version'):
        return str(result['sdl_version'])
    meta = (OUT / result['trace']).with_suffix('.meta.json')
    if meta.exists():
        value = json.loads(meta.read_text()).get('sdl_version')
        return '.'.join(map(str, value)) if isinstance(value, list) else str(value)
    return 'не записана'


data = {lang: load(native[lang]) for lang in languages}
offscreen = {lang: [] for lang in languages}
render_profiles = {lang: [] for lang in languages}
for result in manifest['results']:
    if result['mode'] != 'offscreen' or result['language'] not in languages:
        continue
    rows = load(result)
    # Fixed simulation positions align the measured phase, not wall-clock speed.
    keep = rows['frame'] >= 360
    ms = rows['render_ms'][keep]
    if not len(ms):
        raise RuntimeError('The offscreen run has no post-intro samples')
    lang = result['language']
    offscreen[lang].append({
        'trial': result['trial'], 'mean_ms': float(ms.mean()),
        'p95_ms': float(np.percentile(ms, 95)), 'render_fps': float(1000 / ms.mean()),
    })
    bins = (rows['frame'] / 60).astype(int)
    render_profiles[lang].append(np.array([
        rows['render_ms'][bins == i].mean() for i in range(frames // 60)
    ]))

metrics = {}
for lang in languages:
    if not offscreen[lang]:
        raise RuntimeError(f'No offscreen trials for {lang}')
    rows = data[lang]
    bins = np.floor(rows['elapsed_s']).astype(int)
    # Ignore the incomplete final bin; a fractional tail is not a whole second.
    fps = np.bincount(bins, minlength=seconds + 1)[:seconds]
    steady = rows['frame_ms'][rows['elapsed_s'] >= 6]
    render_mean = statistics.mean(r['mean_ms'] for r in offscreen[lang])
    metrics[lang] = {
        'fps': native[lang]['fps'], 'steady_fps': float(fps[6:].mean()),
        'fps_per_second': fps.tolist(),
        'frame_p95_ms': float(np.percentile(steady, 95)),
        'frame_p99_ms': float(np.percentile(steady, 99)),
        'frame_max_ms': native[lang]['frame']['max_ms'],
        'over_33ms': native[lang]['frame']['over_33ms'],
        'over_50ms': native[lang]['frame']['over_50ms'],
        'render_mean_ms': render_mean, 'render_fps': 1000 / render_mean,
        'render_runs': offscreen[lang], 'sdl_version': sdl_version(native[lang]),
    }
py = metrics['python']
relative = {}
for lang in languages:
    relative[lang] = {
        'native_speedup': metrics[lang]['fps'] / py['fps'],
        'native_fps_change_pct': (metrics[lang]['fps'] / py['fps'] - 1) * 100,
        'render_speedup': py['render_mean_ms'] / metrics[lang]['render_mean_ms'],
        'render_time_reduction_pct': (1 - metrics[lang]['render_mean_ms'] / py['render_mean_ms']) * 100,
    }
summary = dict(metrics, relative_to_python=relative)
if 'rust' in languages:
    # Retain the two-version keys for readers of the earlier comparison.
    summary.update(native_speedup=relative['rust']['native_speedup'],
                   render_speedup=relative['rust']['render_speedup'])
(OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')

fig = plt.figure(figsize=(13.2, 9.8))
gs = fig.add_gridspec(2, 2, height_ratios=[1.55, 1], hspace=0.45, wspace=0.32)
ax = fig.add_subplot(gs[0, :])
for lang in languages:
    ax.plot(np.arange(seconds) + 0.5, metrics[lang]['fps_per_second'],
            color=COLORS[lang], lw=1.9, label=NAMES[lang])
ax.axvspan(0, 6, color='#e8edf2', alpha=0.65)
ax.text(3, 0.98, 'Вступление', ha='center', va='top',
        transform=ax.get_xaxis_transform(), fontsize=9)
ax.set(xlim=(0, seconds), ylim=(0, None), xlabel='Время прогона, с',
       ylabel='Кадры за секунду', title='Реальное окно: FPS без ограничения и VSync')
ax.grid(axis='y')
ax.legend(frameon=False, loc='upper right', ncol=2)

ax = fig.add_subplot(gs[1, 0])
for i, lang in enumerate(languages):
    val = metrics[lang]['fps']
    ax.bar(i, val, color=COLORS[lang], width=.62)
    ax.text(i, val, f'{val:.1f}', ha='center', va='bottom', fontweight='bold')
    if lang != 'python':
        ax.text(i, val * .5, f'{relative[lang]["native_speedup"]:.2f}×', ha='center',
                va='center', color='white', fontweight='bold')
ax.set(xticks=range(len(languages)), xticklabels=[SHORT[lang] for lang in languages],
       ylabel='Средний FPS', title='Оконный FPS · отношение к Python внутри столбцов')
ax.set_ylim(0, max(metrics[lang]['fps'] for lang in languages) * 1.2)
ax.grid(axis='y'); ax.set_axisbelow(True)

ax = fig.add_subplot(gs[1, 1])
for i, lang in enumerate(languages):
    val = metrics[lang]['render_fps']
    runs = [r['render_fps'] for r in offscreen[lang]]
    ax.bar(i, val, color=COLORS[lang], width=.62, alpha=.85)
    ax.scatter(np.full(len(runs), i), runs, s=23, color='#142a40', zorder=4)
    ax.text(i, max([val, *runs]), f'{val:.1f}', ha='center', va='bottom', fontweight='bold')
ax.set(xticks=range(len(languages)), xticklabels=[SHORT[lang] for lang in languages],
       ylabel='1000 / среднее render_ms', title='Обновление и отрисовка CPU · без окна')
ax.set_ylim(0, max(metrics[lang]['render_fps'] for lang in languages) * 1.25)
ax.grid(axis='y'); ax.set_axisbelow(True)
fig.suptitle('Сравнение реализаций: ' + ' · '.join(SHORT[lang] for lang in languages),
             fontsize=18, fontweight='bold', y=.985)
fig.text(.5, .015,
         f'Сцена 1280×960 · снег 2,5 · салюты 5/5 · каждый оконный прогон {seconds} с\n'
         f'Справа — не FPS окна, а запас CPU; точки — {manifest["offscreen_runs"]} отдельных прогона.',
         ha='center', fontsize=9, color='#526477')
save(fig, 'fps_comparison')

fig, (ax, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.2), gridspec_kw={'wspace': .32})
for lang in languages:
    ms = np.sort(data[lang]['frame_ms'][data[lang]['elapsed_s'] >= 6])
    ax.plot(np.maximum(ms, 1e-6), np.arange(1, len(ms) + 1) / len(ms) * 100,
            color=COLORS[lang], lw=1.9, label=NAMES[lang])
ax.set(xlabel='Интервал между кадрами, мс (лог. шкала)', ylabel='Доля кадров, %',
       title='Плавность: распределение времени кадра', ylim=(0, 100))
ax.set_xscale('log'); ax.grid(); ax.legend(frameon=False, loc='lower right')
all_frame_times = np.concatenate([
    data[lang]['frame_ms'][data[lang]['elapsed_s'] >= 6] for lang in languages
])
lo, hi = max(float(all_frame_times.min()), 1e-6), float(all_frame_times.max())
ticks = [m * 10.0 ** power for power in range(-6, 7) for m in (1, 2, 5)
         if lo * .8 <= m * 10.0 ** power <= hi * 1.2]
if len(ticks) > 9:
    ticks = ticks[::int(np.ceil(len(ticks) / 9))]
ax.xaxis.set_major_locator(FixedLocator(ticks))
ax.xaxis.set_major_formatter(FuncFormatter(lambda value, position: f'{value:g}'))
ax.xaxis.set_minor_formatter(NullFormatter())
for lang in languages:
    profiles = np.array(render_profiles[lang])
    avg = profiles.mean(axis=0)
    ax2.plot(np.arange(len(avg)) + .5, avg, color=COLORS[lang], lw=1.9, label=NAMES[lang])
    ax2.fill_between(np.arange(len(avg)) + .5, profiles.min(axis=0), profiles.max(axis=0),
                     color=COLORS[lang], alpha=.12)
ax2.axvspan(27, 34, color='#64748b', alpha=.08)
ax2.text(30.5, .98, 'Серия\nсалютов', transform=ax2.get_xaxis_transform(),
         ha='center', va='top', fontsize=9)
ax2.set(xlabel='Время анимации, с (фиксированный шаг)', ylabel='Среднее render_ms, мс',
        title='Стоимость отрисовки той же фазы сцены', xlim=(0, frames / 60), ylim=(0, None))
ax2.grid(axis='y'); ax2.legend(frameon=False)
fig.suptitle('Задержки кадра и нагрузка отрисовки', fontsize=17, fontweight='bold', y=1.02)
fig.text(.5, -.035,
         'Слева — оконный прогон после 6-й секунды, включая провалы. '
         'Справа — среднее повторов; полоса показывает их диапазон.',
         ha='center', fontsize=9, color='#526477')
save(fig, 'frame_times')

# A zoom keeps the steady section legible when the intro has very high FPS.
fig, ax = plt.subplots(figsize=(13.2, 4.4))
for lang in languages:
    ax.plot(np.arange(6, seconds) + .5, metrics[lang]['fps_per_second'][6:],
            lw=1.9, color=COLORS[lang], label=NAMES[lang])
ax.set(xlim=(6, seconds), ylim=(0, None), xlabel='Время прогона, с', ylabel='FPS',
       title='FPS после вступления: крупный план, 6–60 с')
ax.grid(axis='y'); ax.legend(frameon=False, ncol=2)
save(fig, 'fps_steady')

names = ', '.join(SHORT[lang] for lang in languages)
leader = max(languages, key=lambda lang: metrics[lang]['fps'])
lead = (f'В этом оконном прогоне максимальный средний FPS у **{SHORT[leader]}: '
        f'{metrics[leader]["fps"]:.1f} FPS**. Python дал **{py["fps"]:.1f} FPS**. '
        f'Отношение к Python — **{relative[leader]["native_speedup"]:.2f}×** '
        f'({relative[leader]["native_fps_change_pct"]:+.1f}%).')
header = '| Показатель | ' + ' | '.join(NAMES[lang] for lang in languages) + ' |'
separator = '| --- | ' + ' | '.join('---:' for _ in languages) + ' |'
rows = [header, separator]
fields = [
    ('Средний FPS реального окна, весь прогон', lambda m: f'{m["fps"]:.2f}'),
    ('FPS после вступления, 6–60 с', lambda m: f'{m["steady_fps"]:.2f}'),
    ('p95 интервала кадра после вступления, мс', lambda m: f'{m["frame_p95_ms"]:.3f}'),
    ('p99 интервала кадра после вступления, мс', lambda m: f'{m["frame_p99_ms"]:.3f}'),
    ('Максимальный интервал кадра, мс', lambda m: f'{m["frame_max_ms"]:.3f}'),
    ('Кадров дольше 33 мс / 50 мс', lambda m: f'{m["over_33ms"]} / {m["over_50ms"]}'),
    ('Среднее обновление и отрисовка без окна, мс', lambda m: f'{m["render_mean_ms"]:.3f}'),
    ('Предельная скорость самой отрисовки, кадров/с', lambda m: f'{m["render_fps"]:.2f}'),
    ('Версия динамически загруженной SDL2', lambda m: m['sdl_version']),
]
for label, value in fields:
    rows.append('| ' + label + ' | ' + ' | '.join(value(metrics[lang]) for lang in languages) + ' |')
changes = []
for lang in languages:
    if lang == 'python':
        continue
    r = relative[lang]
    changes.append(f'- **{SHORT[lang]}**: оконный FPS / Python **{r["native_speedup"]:.2f}×** '
                   f'({r["native_fps_change_pct"]:+.1f}%); производительность отрисовки '
                   f'**{r["render_speedup"]:.2f}×**, затраты времени на отрисовку '
                   f'изменились на **{-r["render_time_reduction_pct"]:+.1f}%**.')
shared = manifest.get('shared_sdl_directory')
sdl_note = ('Все версии загружали **одну и ту же SDL2**, через `DYLD_LIBRARY_PATH` из каталога Pygame. '
            'Это выравнивание применяется только к сравнению: обычные C/Rust/Go-программы '
            'самостоятельны и используют системную SDL2.' if shared else
            'Версии SDL2 не выравнивались в этом более раннем прогоне; они указаны в таблице. '
            'Не следует относить различия вывода только к языку.')
validation_note = ''
validation_path = HERE / 'validation/validation.json'
if validation_path.exists():
    validation = json.loads(validation_path.read_text())
    checked = [validation.get(f'{lang}-{phase}', {}) for lang in ('c', 'go')
               for phase in ('static', 'dynamic')]
    if all(item.get('mean_absolute_rgb_difference') == 0.0 for item in checked):
        validation_note = ('- Отдельно проверены две сцены Rust/C/Go — статическая и динамический кадр 540. '
                           'Их декодированные RGB-пиксели совпали полностью. Это проверка двух кадров, '
                           'а не доказательство идентичности каждого кадра. Результаты: '
                           '[validation.json](../validation/validation.json).\n')
report = f'''# {names}: сравнение без ограничения FPS

{lead}

{chr(10).join(changes)}

{chr(10).join(rows)}

![FPS](fps_comparison.png)

![FPS после вступления](fps_steady.png)

![Время кадра](frame_times.png)

## Что именно измерено

1. **FPS графического приложения** — весь цикл: обновление сцены, отрисовка, загрузка текстуры и отправка кадра SDL. Ограничители FPS и VSync выключены. Это скорость производства/отправки кадров; физический монитор ограничен своей частотой обновления и не обязан показывать каждый кадр при FPS выше неё.
2. **Стоимость обновления и отрисовки CPU** — `render_ms` в фиксированном прогоне без окна. Этот участок включает обновление физики и рисование сцены (в Python также получение пустой очереди SDL-событий), но не загрузку текстуры и не вывод. Предельная скорость рассчитана как `1000 / среднее render_ms`; это не обещанный FPS монитора. В этот показатель не входят SDL dummy-показ Python и другие затраты вывода.
3. **Плавность** — p95/p99 и распределение интервалов между кадрами. Для распределения исключены первые 6 секунд вступления. Общий средний FPS, максимумы и число длинных кадров учитывают весь оконный прогон; выбросы не удалялись.

## Условия и ограничения

- {manifest['os']}, {manifest['machine']}. Оптимизированные бинарники: Rust `--release`, C `-O3`, Go обычная оптимизированная сборка без race/debug.
- Native: по **{seconds} секунд** последовательно, монитор 0, одинаковый размер реального окна **{native['python']['window_size']}**, внутренняя сцена **1280×960**, SDL Metal.
- {sdl_note}
- Максимальный снег 2,5, салюты 5/5, seed 12. Изменения настроек и клики отключены, Esc завершает прогон. Сборки и тесты не выполняются параллельно с измерением.
- Python-ограничители сняты только инструментирующей обёрткой `python_bench.py`: `Clock.tick` не ждёт, Renderer создаётся с `vsync=False`. Исходники и обычный запуск Python не изменены.
- Offscreen: **{manifest['offscreen_runs']} прогона по {frames} кадров на версию**, фиксированный шаг 1/60 секунды; языки ротируются между повторами. Для среднего `render_ms` исключены первые 360 кадров (6 секунд вступления). Точки на графике — отдельные повторы, полоса на профиле отрисовки — их минимум/максимум, не доверительный интервал.
- Rust, C и Go используют общие статические текстуры; C и Go читают подготовленный пакет, но физика, RNG и пиксельная отрисовка исполняются на своём языке. Загрузка и генерация ресурсов происходят до замера. У Python отличаются RNG, растеризация шрифта и детали изображений. Это сравнение реализаций одной сцены, а не побитово одинаковой нагрузки или универсальной скорости языков.
{validation_note}\
- На язык выполнен один оконный прогон. Фоновые процессы, температура, порядок запуска, оконный композитор и смена фокуса могут влиять на результат, особенно на редкие длинные кадры. Небольшие различия не являются доказанной статистически значимой разницей.
- Целостность Python-файлов проверена до/после. Контрольные суммы, команды, версии SDL и настройки сохранены в [manifest.json](manifest.json). Сырые CSV, stdout/stderr и JSON каждого процесса находятся рядом.

## Повторить

Из корня проекта, после сборки всех нужных бинарников:

```sh
.venv/bin/python -B rust/benchmarks/compare.py
rust/.bench-venv/bin/python rust/benchmarks/plot_comparison.py
```

По умолчанию стенд использует `comparison-four`. Для нового опыта укажите `--output другое-имя`; для продолжения прерванного — `--resume`. Ограничить набор можно через `--languages python,rust`. Материализация графиков требует Matplotlib и NumPy; они установлены отдельно в `rust/.bench-venv`. Сценарии и сами программы не устанавливают зависимости в исходное окружение Python.
'''
(OUT / 'REPORT.md').write_text(report)
print(json.dumps({'output': str(OUT), 'metrics': metrics, 'relative_to_python': relative},
                 ensure_ascii=False, indent=2))
