"""Ordered narration montage: frame-budgeted trim and speed fitting."""
import math
import random
from pathlib import Path

IMAGES={'.jpg','.jpeg','.png','.bmp','.webp'}

def natural_key(path):
    import re
    return tuple((1,int(part)) if part.isdigit() else (0,part.casefold()) for part in re.split(r'(\d+)',Path(path).name))

def clips_for(job,folder_files):
    if job.get('clips') is not None:
        return [dict(c) for c in job['clips']]
    return [dict(path=str(p),start=0,end=None,speed=1) for p in folder_files]

def validate_clip(clip):
    p=Path(clip['path'])
    if not p.is_file():raise ValueError('Missing clip: '+str(p))
    start=float(clip.get('start',0)); end=clip.get('end'); end=None if end in (None,'') else float(end)
    speed=float(clip.get('speed',1))
    if not math.isfinite(start) or start<0 or (end is not None and (not math.isfinite(end) or end<=start)) or not math.isfinite(speed) or not .05<=speed<=20:raise ValueError('Invalid trim or speed for '+p.name)
    if p.suffix.lower() in IMAGES and (start!=0 or end is not None):raise ValueError('Trim is only available for videos.')
    rotation=int(clip.get('rotation',0))
    if rotation not in (0,90,180,270):raise ValueError('Rotation must be 0, 90, 180 or 270.')
    return dict(path=str(p.resolve()),start=start,end=end,speed=speed,rotation=rotation,mirror=bool(clip.get('mirror',False)),gray=bool(clip.get('gray',False)))

def make_plan(clips,duration,fps,probe,mode='fit',image_seconds=5,reuse=True):
    if not math.isfinite(duration) or duration<=0:raise ValueError('Invalid narration duration')
    target=max(1,round(duration*fps)); prepared=[]
    for raw in clips:
        c=validate_clip(raw); image=Path(c['path']).suffix.lower() in IMAGES
        if image:
            source=image_seconds
        else:
            length=probe(c['path'],'v')
            if not math.isfinite(length) or length<=0:raise ValueError('Invalid source duration: '+c['path'])
            end=length if c['end'] is None else min(c['end'],length)
            source=end-c['start']
            if source<=0:raise ValueError('Trim starts beyond video end: '+c['path'])
        prepared.append(dict(c,image=image,source=source,nominal=source/c['speed']))
    if not prepared:raise ValueError('No clips selected.')
    if mode=='fit':
        if len(prepared)>target:raise ValueError('More clips than output frames. Remove clips or increase FPS.')
        total=sum(c['nominal'] for c in prepared); cumulative=0; prev=0; plan=[]
        for i,c in enumerate(prepared):
            cumulative+=c['nominal']
            boundary=target if i==len(prepared)-1 else min(target-(len(prepared)-i-1),max(prev+1,round(cumulative/total*target)))
            frames=boundary-prev;prev=boundary
            plan.append(dict(c,frames=frames,actual_speed=c['source']/(frames/fps)))
        return plan
    if mode!='trim':raise ValueError('Unknown montage mode')
    plan=[];remaining=target;index=0
    while remaining:
        if index>=len(prepared) and not reuse:
            raise ValueError('Selected clips are too short for the narration. Choose Fit to narration, add clips or allow reuse.')
        c=prepared[index%len(prepared)]
        frames=min(remaining,max(1,round(c['nominal']*fps)))
        source=min(c['source'],frames/fps*c['speed'])
        plan.append(dict(c,source=source,frames=frames,actual_speed=c['speed']))
        remaining-=frames;index+=1
        if index>100000:raise ValueError('Too many clips; use Fit to narration.')
    return plan

def render_plan(plan,settings,tmp,invoke):
    fps=settings['fps']; w,h=settings['resolution']; codec=settings['codec']; tmp=Path(tmp)
    def encode_all(selected_codec):
        paths=[]
        for i,c in enumerate(plan):
            frames=c['frames']; seconds=frames/fps; out=tmp/f'part_{i:06d}.mp4'
            print(f'@PROGRESS {10+80*i/len(plan):.1f} Clip {i+1}/{len(plan)}: {Path(c["path"]).name} ({seconds:.2f}s, {c["actual_speed"]:.2f}x)',flush=True)
            cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-y','-filter_threads','1']
            if c['image']:cmd+=['-loop','1','-framerate',str(fps),'-i',c['path']]
            else:cmd+=['-ss',f'{c["start"]:.9f}','-i',c['path']]
            # Trim in source time, then change presentation timestamps before output FPS.
            timing='' if c['image'] else f'trim=duration={c["source"]:.9f},setpts=(PTS-STARTPTS)/{c["actual_speed"]:.12g},'
            rotation={0:'',90:'transpose=clock,',180:'hflip,vflip,',270:'transpose=cclock,'}[c.get('rotation',0)]
            transforms=rotation+('hflip,' if c.get('mirror') else '')+('hue=s=0,' if c.get('gray') else '')
            framing=settings.get('framing','contain');bg=settings.get('background','black')
            if framing=='cover':geometry=f'scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={w}:{h},setsar=1'
            elif framing=='stretch':geometry=f'scale={w}:{h},setsar=1'
            else:geometry=f'scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color={bg},setsar=1'
            vf=timing+transforms+geometry+f',fps={fps},tpad=stop_mode=clone:stop_duration={seconds+1/fps:.9f},trim=end_frame={frames},setpts=PTS-STARTPTS,format=yuv420p'
            cmd+=['-map','0:v:0','-an','-sn','-dn','-vf',vf,'-frames:v',str(frames),'-c:v',selected_codec]
            if selected_codec=='libx264':cmd+=['-preset',settings['preset'],'-crf',str(settings['crf']),'-threads',str(settings.get('threads',2))]
            elif selected_codec=='h264_nvenc':cmd+=['-preset','p4','-rc','vbr','-cq',str(settings['crf'])]
            elif selected_codec=='h264_amf':cmd+=['-quality','balanced','-rc','cqp','-qp_i',str(settings['crf']),'-qp_p',str(settings['crf'])]
            cmd+=['-pix_fmt','yuv420p','-video_track_timescale',str(fps*1000),out]
            invoke(cmd);paths.append(out)
        return paths
    try:paths=encode_all(codec)
    except RuntimeError:
        if codec=='libx264':raise
        print('Hardware encoding failed. Retrying ordered montage using CPU libx264.',flush=True)
        paths=encode_all('libx264')
    # Relative, generated names avoid escaping arbitrary user paths in the concat file.
    manifest=tmp/'concat.txt';manifest.write_text(''.join("file '"+p.name+"'\n" for p in paths),encoding='ascii')
    visual=tmp/'visual.mp4'
    invoke(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-y','-f','concat','-safe','1','-i',manifest,'-map','0:v:0','-c:v','copy',visual])
    return visual
