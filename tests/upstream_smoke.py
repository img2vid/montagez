"""Real upstream integration test; requires the pinned checkout and FFmpeg."""
import sys, tempfile, subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from studio import DEFAULT, options
from worker import render, probe

engine=Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as d:
    root=Path(d); media=root/'media'; media.mkdir(); audio=root/'voice.wav'; out=root/'output'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=500:duration=5','-c:a','pcm_s16le',str(audio)],check=True)
    for i,c in enumerate(['red','blue','green']):
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'color=c={c}:s=160x120','-frames:v','1','-threads','1',str(media/f'{i}.png')],check=True)
    cfg=options(dict(DEFAULT,montage_mode='legacy',resolution='160x120',fps='25',min_clip_duration='2',max_clip_duration='3',effects=False,preset='ultrafast'))
    p=render(dict(engine=str(engine),audio=str(audio),media=str(media),output=str(out),settings=cfg))
    assert p.is_file() and abs(probe(p,'a')-5)<.15 and abs(probe(p,'v')-5)<.2
    print('Upstream integration passed:',p.name)
