"""Process isolation adapter for the actual upstream mov3 engine."""
import json, os, shutil, subprocess, sys, tempfile, traceback
from pathlib import Path
from studio import media_files, DATA
import ffmpeg_setup
from timeline import clips_for, make_plan, render_plan

def invoke(cmd):
    p=subprocess.run([str(x) for x in cmd],stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8',errors='replace')
    if p.returncode: raise RuntimeError(p.stderr[-4500:] or 'FFmpeg failed')
    return p.stdout

def probe(path, kind):
    raw=invoke(['ffprobe','-v','error','-select_streams',kind+':0','-show_entries','stream=duration:format=duration','-of','json',path]); data=json.loads(raw)
    if not data.get('streams'):raise ValueError('No '+kind+' stream in '+str(path))
    duration=data['streams'][0].get('duration')
    if duration in (None,'N/A'):duration=data['format']['duration']
    return float(duration)

def stage(source, target):
    try:os.link(source,target)
    except OSError:
        try:target.symlink_to(source.resolve())
        except OSError:shutil.copy2(source,target)

def unique_output(folder, stem):
    for n in range(1,100000):
        p=folder/(stem+'_final'+('' if n==1 else '_'+str(n))+'.mp4')
        if not p.exists():return p
    raise RuntimeError('Too many output files')

def mux(video,audio,out,duration,fps,preset,crf,settings=None):
    settings=settings or {}
    vdur=probe(video,'v'); delta=duration-vdur
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-y','-i',video,'-i',audio,'-map','0:v:0','-map','1:a:0']
    if delta>1/max(fps,1):
        print(f'Extending final frame by {delta:.3f} s to preserve narration.',flush=True)
        cmd+=['-vf',f'tpad=stop_mode=clone:stop_duration={delta+2/fps:.6f}','-c:v','libx264','-preset',preset,'-crf',str(crf),'-pix_fmt','yuv420p']
    else:cmd+=['-c:v','copy']
    filters=[]
    if settings.get('normalize'):filters+=['loudnorm=I=-16:TP=-1.5:LRA=11']
    if settings.get('volume',100)!=100:filters+=[f'volume={settings["volume"]/100:.4f}']
    fade_in=min(duration,float(settings.get('audio_fade_in',0)));fade_out=min(duration,float(settings.get('audio_fade_out',0)))
    if fade_in:filters+=[f'afade=t=in:st=0:d={fade_in:.6f}']
    if fade_out:filters+=[f'afade=t=out:st={duration-fade_out:.6f}:d={fade_out:.6f}']
    if filters:cmd+=['-af',','.join(filters)]
    cmd+=['-c:a','aac','-b:a',str(settings.get('audio_bitrate',192))+'k','-t',f'{duration:.6f}','-movflags','+faststart',out];invoke(cmd)
    if abs(probe(out,'a')-duration)>0.15 or abs(probe(out,'v')-duration)>max(.2,2/fps):raise RuntimeError('Output duration validation failed')

def render(spec):
    if getattr(sys,'frozen',False):
        if os.name=='nt':
            import ctypes
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        elif 'LD_LIBRARY_PATH_ORIG' in os.environ:
            os.environ['LD_LIBRARY_PATH']=os.environ['LD_LIBRARY_PATH_ORIG']
        else:
            os.environ.pop('LD_LIBRARY_PATH',None)
    if not ffmpeg_setup.find(DATA):raise RuntimeError('FFmpeg with libx264 unavailable. Run Engine & setup first.')
    settings=spec['settings']; mode=settings.get('montage_mode','legacy')
    if mode in ('fit','trim'):
        import random
        audio=Path(spec['audio']).resolve();out=Path(spec['output']).resolve();out.mkdir(parents=True,exist_ok=True)
        duration=probe(audio,'a');final=unique_output(out,audio.stem)
        clips=clips_for(spec,[] if 'clips' in spec else media_files(spec['media']))
        if settings['selection_mode']=='random':random.shuffle(clips)
        plan=make_plan(clips,duration,settings['fps'],probe,mode,settings['max_clip_duration'],settings['allow_reuse'])
        with tempfile.TemporaryDirectory(prefix='montage-ordered-') as temp, tempfile.TemporaryDirectory(prefix='.montage-',dir=out) as partial:
            visual=render_plan(plan,settings,temp,invoke);dest=Path(partial)/'final.mp4'
            print('@PROGRESS 95.0 Adding narration and validating output',flush=True)
            mux(visual,audio,dest,duration,settings['fps'],settings['preset'],settings['crf'],settings)
            shutil.move(dest,final)
        if settings['metrics']:final.with_suffix('.json').write_text(json.dumps(dict(mode=mode,source_duration=duration,settings=settings,clips=plan,output_file=str(final)),indent=2),encoding='utf-8')
        print('@PROGRESS 100.0 Complete',flush=True);print('Saved '+str(final),flush=True)
        return final
    engine_path=Path(spec['engine']).resolve(); sys.path.insert(0,str(engine_path))
    from src.config.loader import load_config,get_config_loader
    from src.core.engine import VideoEngine,JobStatus
    from src.effects.effects import EffectType
    from src.utils.logger import setup_logger
    settings=spec['settings']; audio=Path(spec['audio']).resolve(); out=Path(spec['output']).resolve(); duration=probe(audio,'a')
    if duration<=0:raise ValueError('Audio duration is zero')
    out.mkdir(parents=True,exist_ok=True); final=unique_output(out,audio.stem)
    logdir=out/'logs'; logdir.mkdir(exist_ok=True); setup_logger(log_dir=str(logdir),log_level=settings['log_level'])
    with tempfile.TemporaryDirectory(prefix='montage-render-') as temp, tempfile.TemporaryDirectory(prefix='.montage-',dir=out) as partial:
        tmp=Path(temp); staged=tmp/'media'/audio.stem; staged.mkdir(parents=True); result_dir=Path(partial); encoded=tmp/'clips';encoded.mkdir()
        for i,c in enumerate(clips_for(spec,[] if 'clips' in spec else media_files(spec['media']))):
            source=Path(c['path']);stage(source,staged/(f'{i:08d}'+source.suffix.lower()))
        transition_enabled=settings['transitions'] and settings['mode']=='quality' and settings['overlap_duration']>0
        overlap=settings['overlap_duration'] if transition_enabled else 0.0
        loader=get_config_loader(); fx=loader.load_effects().setdefault('effects',{}); fx.update(effect_probability=settings['effect_probability'],pan_amount=settings['pan_amount'])
        overrides={k:v for k,v in settings.items() if k in ('resolution','fps','codec','preset','crf','mode','min_clip_duration','max_clip_duration','selection_mode','soft_budget_tolerance','anti_consecutive','min_media_files','log_level')}
        overrides.update(media_dir=str(staged.parent),audio_dir=str(audio.parent),output_dir=str(result_dir),logs_dir=str(logdir),temp_dir=str(encoded),overlap_duration=overlap,prompt_on_shortage=False,warn_insufficient_media=not settings['allow_reuse'],metrics_enabled=settings['metrics'])
        def run(codec):
            overrides['codec']=codec; config=load_config(overrides=overrides)
            eng=VideoEngine(config,progress_callback=lambda m,p:print(f'@PROGRESS {p:.1f} {m}',flush=True))
            if not settings['effects']:eng.effects_engine.select_random_effect=lambda:EffectType.NONE
            original=eng.ffmpeg.concatenate_clips
            def concatenate(clip_paths,output_path,audio_path=None,transition_duration=.5,transitions=None):
                visual=tmp/'visual.mp4'; visual.unlink(missing_ok=True)
                use=transition_enabled and bool(transitions) and len(clip_paths)<=40
                if transition_enabled and len(clip_paths)>40:print('Long render: using cut transitions to avoid oversized FFmpeg filter graphs.',flush=True)
                ok=original(clip_paths,str(visual),None,overlap if use else 0,transitions if use else None)
                if not ok and use:
                    print('Transition rendering failed; retrying with cuts.',flush=True);visual.unlink(missing_ok=True);ok=original(clip_paths,str(visual),None,0,None)
                if not ok:return False
                mux(str(visual),str(audio),str(output_path),duration,settings['fps'],settings['preset'],settings['crf']);return True
            eng.ffmpeg.concatenate_clips=concatenate
            orig_clip=eng._process_clip; failures=[]
            def checked(*args,**kwargs):
                value=orig_clip(*args,**kwargs)
                if not value:failures.append(1);raise RuntimeError('A clip could not be encoded; refusing incomplete montage.')
                return value
            eng._process_clip=checked
            result=eng.process_audio_file(str(audio),user_confirm_callback=lambda _:settings['allow_reuse'])
            if result.status!=JobStatus.COMPLETED or failures:raise RuntimeError(result.error_message or 'Upstream render failed')
            return result
        try:result=run(settings['codec'])
        except Exception:
            if settings['codec']=='libx264':raise
            print('Hardware encoding failed. Retrying entire job using CPU libx264.',flush=True)
            for p in encoded.iterdir():
                if p.is_file():p.unlink()
            result=run('libx264')
        shutil.move(result.output_file,str(final)); print('Saved '+str(final),flush=True)
        if settings['metrics']:
            report=result.to_dict();report.update(output_file=str(final),source_duration=duration,settings=settings)
            final.with_suffix('.json').write_text(json.dumps(report,indent=2,default=str),encoding='utf-8')
    return final

if __name__=='__main__':
    try:render(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')))
    except Exception:traceback.print_exc();sys.exit(1)
