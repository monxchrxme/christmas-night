"""Sequential uncapped comparison; original Python files are read, never edited.

Native measures the whole displayed application. Fixed-step offscreen runs expose
render_ms separately, so SDL dummy presentation is not mistaken for rendering.
"""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
RUST = ROOT / 'rust'
LANGUAGES = ('python', 'rust', 'c', 'go')
BINARIES = {
    'rust': RUST / 'target/release/winter-night',
    'c': ROOT / 'c/build/winter-night',
    'go': ROOT / 'go/build/winter-night',
}
SOURCE_FILES = ('christmas.py', 'window_placement.py', 'test_christmas.py', 'requirements.txt', 'README.md')


def source_hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCE_FILES}


def parse_json_output(output):
    decoder = json.JSONDecoder()
    for index, char in enumerate(output):
        if char != '{':
            continue
        try:
            result, _ = decoder.raw_decode(output[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(result, dict) and {'fps', 'frames', 'seconds'} <= result.keys():
            return result
    raise RuntimeError('No benchmark JSON was found in stdout')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=60)
    parser.add_argument('--render-runs', type=int, default=3)
    parser.add_argument('--frames', type=int, default=3600)
    parser.add_argument('--output', default='comparison-four')
    parser.add_argument('--languages', default=','.join(LANGUAGES))
    parser.add_argument('--display', type=int, default=0)
    parser.add_argument('--system-sdl', action='store_true', help='Do not align SDL library versions on macOS')
    parser.add_argument('--preflight-only', action='store_true')
    parser.add_argument('--resume', action='store_true', help='Resume an incomplete run with matching settings')
    opts = parser.parse_args()
    languages = tuple(opts.languages.split(','))
    if not languages or len(set(languages)) != len(languages) or any(lang not in LANGUAGES for lang in languages):
        parser.error('languages must be a unique subset of python,rust,c,go')
    if opts.seconds < 1 or opts.frames < 1 or opts.render_runs < 0 or opts.display < 0:
        parser.error('seconds/frames must be positive; runs/display must be nonnegative')
    if Path(opts.output).is_absolute() or '..' in Path(opts.output).parts:
        parser.error('output must stay inside rust/benchmarks')
    out = RUST / 'benchmarks' / opts.output
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / 'manifest.json'
    if manifest_path.exists() and not opts.resume:
        parser.error(f'{manifest_path} exists; choose another --output or use --resume')
    python = ROOT / '.venv/bin/python'
    if 'python' in languages and not python.is_file():
        parser.error(f'Python benchmark environment not found: {python}')
    for language in languages:
        if language != 'python' and not BINARIES[language].is_file():
            parser.error(f'Build {language} first: {BINARIES[language]}')

    before = source_hashes()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYGAME_HIDE_SUPPORT_PROMPT='1')
    if platform.system() == 'Darwin':
        env['SDL_RENDER_DRIVER'] = 'metal'
    shared_sdl = None
    if platform.system() == 'Darwin' and not opts.system_sdl:
        candidates = sorted((ROOT / '.venv/lib').glob('python*/site-packages/pygame/.dylibs'))
        if not candidates:
            parser.error('Pygame SDL library not found; use --system-sdl to accept different versions')
        shared_sdl = str(candidates[0])
        env['DYLD_LIBRARY_PATH'] = shared_sdl
    protocol = dict(languages=list(languages), native_seconds=opts.seconds,
                    offscreen_frames=opts.frames, offscreen_runs=opts.render_runs,
                    display=opts.display, shared_sdl_directory=shared_sdl,
                    scene_size=[1280, 960], snow=2.5, firework_level=5, seed=12,
                    fps_limit=None, vsync=False)
    results = []
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text())
        if previous['settings'] != protocol or previous['source_hashes_before'] != before:
            parser.error('Resume settings or Python source hashes do not match')
        results = previous['results']

    def checkpoint(complete=False):
        after = source_hashes()
        if before != after:
            raise RuntimeError('An original Python file changed during measurement')
        manifest = dict(protocol='uncapped native + fixed-step offscreen; sequential; optimized binaries',
                        complete=complete, settings=protocol,
                        os=platform.platform(), machine=platform.machine(),
                        native_seconds=opts.seconds, offscreen_frames=opts.frames,
                        offscreen_runs=opts.render_runs, languages=list(languages),
                        shared_sdl_directory=shared_sdl,
                        source_hashes_before=before, source_hashes_after=after,
                        python_sources_unchanged=True, results=results)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')

    def run(language, mode, trial, extra):
        name = f'{mode}-{language}-{trial}'
        existing = next((r for r in results if (r['language'], r['mode'], r['trial']) == (language, mode, trial)), None)
        if existing and (out / existing['trace']).is_file():
            print(f'SKIP {name} (already measured)', flush=True)
            return existing
        trace = out / f'{name}.csv'
        command = ([str(python), '-B', str(RUST / 'benchmarks/python_bench.py'), '--display-index', str(opts.display)]
                   if language == 'python' else [str(BINARIES[language]), '--benchmark-lock', '--display', str(opts.display)])
        command += ['--size', '1280x960', '--snow', '2.5', '--fireworks', '5', '--seed', '12',
                    '--trace', str(trace), *extra]
        print(f'START {name}', flush=True)
        started = time.perf_counter()
        with (out / f'{name}.stdout').open('w') as stdout, (out / f'{name}.stderr').open('w') as stderr:
            completed = subprocess.run(command, cwd=ROOT, env=env, stdout=stdout, stderr=stderr)
        if completed.returncode:
            raise RuntimeError(f'{name} failed: {(out / f"{name}.stderr").read_text()}')
        data = parse_json_output((out / f'{name}.stdout').read_text())
        if mode == 'native' and data['seconds'] < opts.seconds - 0.25:
            raise RuntimeError(f'{name}: benchmark was stopped early')
        if data.get('snow') != 2.5 or data.get('firework_level') != 5:
            raise RuntimeError(f'{name}: workload changed during benchmark')
        if data.get('vsync', False) or data.get('fps_limit') is not None:
            raise RuntimeError(f'{name}: VSync or a frame cap was active')
        if not math.isfinite(data['fps']) or data['frames'] < 1:
            raise RuntimeError(f'{name}: invalid frame count/FPS')
        with trace.open() as file:
            rows = list(csv.DictReader(file))
        if len(rows) != data['frames']:
            raise RuntimeError(f'{name}: trace has {len(rows)} rows for {data["frames"]} frames')
        for row in rows:
            if not all(math.isfinite(float(row[key])) and float(row[key]) >= 0
                       for key in ('elapsed_s', 'frame_ms', 'render_ms', 'present_ms')):
                raise RuntimeError(f'{name}: invalid timing sample')
        if mode == 'offscreen' and data['frames'] != opts.frames:
            raise RuntimeError(f'{name}: fixed-step render run ended early')
        if language == 'python':
            metadata = json.loads(trace.with_suffix('.meta.json').read_text())
            data['instrumentation'] = metadata
            data['sdl_version'] = '.'.join(map(str, metadata['sdl_version']))
        data.update(language=language, mode=mode, trial=trial, trace=trace.name,
                    command=command, process_seconds=time.perf_counter() - started)
        (out / f'{name}.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
        results.append(data)
        checkpoint()
        print(f'DONE {name}: {data["fps"]:.2f} FPS; render median {data["render"]["median_ms"]:.3f} ms', flush=True)
        return data

    # Fail fast on missing resources, incompatible CLI and the wrong dynamic SDL.
    preflight = [run(lang, 'preflight', 0, ['--headless', '--frames', '3', '--benchmark', '3600']) for lang in languages]
    versions = {str(r.get('sdl_version')) for r in preflight}
    if shared_sdl and (len(versions) != 1 or 'None' in versions):
        raise RuntimeError(f'Expected one dynamically loaded SDL version; received {versions}')
    if opts.preflight_only:
        checkpoint()
        print(f'PREFLIGHT COMPLETE {out}', flush=True)
        return
    for lang in languages:
        run(lang, 'native', 1, ['--fullscreen', '--benchmark', str(opts.seconds)])
    native = [r for r in results if r['mode'] == 'native']
    if len({tuple(r['window_size']) for r in native}) != 1:
        raise RuntimeError('Native output window sizes differ; do not compare FPS')
    for trial in range(1, opts.render_runs + 1):
        shift = trial % len(languages)
        order = languages[shift:] + languages[:shift]
        for lang in order:
            run(lang, 'offscreen', trial, ['--headless', '--frames', str(opts.frames), '--benchmark', '3600'])
    checkpoint(complete=True)
    print(f'COMPLETE {out}', flush=True)


if __name__ == '__main__':
    main()
