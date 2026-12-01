"""Render native ports independently and compare their shared static scene."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'rust/benchmarks/validation'
OUT.mkdir(parents=True,exist_ok=True)
programs={'rust':ROOT/'rust/target/release/winter-night',
          'c':ROOT/'c/build/winter-night', 'go':ROOT/'go/build/winter-night'}
results={}
for name,program in programs.items():
    if not program.exists():raise SystemExit(f'Build {program} first')
    for mode,extra in [('static',['--frames','1','--reduced-motion','--snow','0']),
                       ('dynamic',['--frames','540','--snow','2.5','--fireworks','5'])]:
        output=OUT/f'{name}-{mode}.png'
        command=[str(program),'--headless','--seed','12','--size','1280x960',*extra,'--screenshot',str(output)]
        result=subprocess.run(command,cwd=program.parent.parent,capture_output=True,text=True)
        if result.returncode:raise RuntimeError(f'{name}/{mode}: {result.stdout}\n{result.stderr}')
        image=np.asarray(Image.open(output).convert('RGBA'))
        if image.shape!=(960,1280,4):raise AssertionError((name,mode,image.shape))
        if not np.all(image[:,:,3]==255):raise AssertionError(f'{name} exported nonopaque frame')
        results[f'{name}-{mode}']={'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
                                  'mean_rgb':image[:,:,:3].mean(axis=(0,1)).tolist()}
for mode in ['static','dynamic']:
    reference=np.asarray(Image.open(OUT/f'rust-{mode}.png').convert('RGB')).astype(np.int16)
    for name in ['c','go']:
        image=np.asarray(Image.open(OUT/f'{name}-{mode}.png').convert('RGB')).astype(np.int16)
        diff=np.abs(image-reference)
        result=results[f'{name}-{mode}']
        result['mean_absolute_rgb_difference']=float(diff.mean())
        result['different_pixel_percent']=float(np.any(diff>0,axis=2).mean()*100)
        if mode=='static' and diff.mean()>1:
            raise AssertionError(f'{name}: static scene differs too much: {result}')
for line in (ROOT/'rust/benchmarks/python-files.sha256').read_text().splitlines():
    expected,name=line.split(None,1)
    if hashlib.sha256((ROOT/name.strip()).read_bytes()).hexdigest()!=expected:
        raise AssertionError(f'Original file changed: {name}')
results['python_sources_unchanged']=True
(OUT/'validation.json').write_text(json.dumps(results,indent=2)+'\n')
print(json.dumps(results,indent=2))
