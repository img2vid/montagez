import json, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from studio import DEFAULT, options
from worker import probe

engine,exe=map(lambda p:Path(p).resolve(),sys.argv[1:3])
with tempfile.TemporaryDirectory() as d:
    root=Path(d); media=root/'media'; media.mkdir(); audio=root/'voice.wav'; out=root/'output'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=500:duration=5','-c:a','pcm_s16le',str(audio)],check=True)
    for i,c in enumerate(['red','blue','green']):
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'color=c={c}:s=160x120','-frames:v','1','-threads','1',str(media/f'{i}.png')],check=True)
    cfg=options(dict(DEFAULT,montage_mode='legacy',resolution='160x120',fps='25',min_clip_duration='2',max_clip_duration='3',effects=False,preset='ultrafast'))
    job=root/'job.json'; job.write_text(json.dumps(dict(engine=str(engine),audio=str(audio),media=str(media),output=str(out),settings=cfg)),encoding='utf-8')
    subprocess.run([str(exe),'--worker',str(job)],check=True,timeout=300)
    p=out/'voice_final.mp4'; assert p.is_file() and abs(probe(p,'a')-5)<.15 and abs(probe(p,'v')-5)<.2

    # Exercise ordered mode in the packaged worker as well.
    for i,c in enumerate(['red','blue']):
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'color=c={c}:s=160x120:r=25:d=1','-c:v','libx264','-pix_fmt','yuv420p',str(media/f'{i}.mp4')],check=True)
    cfg['montage_mode']='fit'
    job.write_text(json.dumps(dict(engine=str(engine),audio=str(audio),media=str(media),clips=[dict(path=str(media/'1.mp4')),dict(path=str(media/'0.mp4'))],output=str(out),settings=cfg)),encoding='utf-8')
    subprocess.run([str(exe),'--worker',str(job)],check=True,timeout=300)
    p=out/'voice_final_2.mp4';assert p.is_file() and abs(probe(p,'a')-5)<.15 and abs(probe(p,'v')-5)<.2
