"""Montagez: desktop front-end for a local mov3 checkout."""
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import ffmpeg_setup
from timeline import natural_key, clips_for, validate_clip
from media_editor import EditorMixin, AUDIO, MEDIA
from design import ScrollPage, theme, toolbar
from enhancements import ExtraMixin, EXTRA, PRESETS

ROOT = Path(__file__).resolve().parent
FROZEN = bool(getattr(sys, 'frozen', False))
DATA = Path(os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_DATA_HOME') or (Path.home() / '.local' / 'share')) / 'OpenMuktiMontage'
ENGINE = DATA / 'mov3'
PIN = '9b7cfb376288334d8b09ee9a004aa3e700617492'
DEFAULT = dict(montage_mode='fit', resolution='1920x1080', fps='30', mode='fast', min_clip_duration='3', max_clip_duration='8', codec='libx264', preset='fast', crf='23', selection_mode='sequential', overlap_duration='0.5', soft_budget_tolerance='0.25', anti_consecutive=True, effects=True, effect_probability='0.75', pan_amount='0.10', transitions=True, allow_reuse=True, min_media_files='3', metrics=True, log_level='INFO', **EXTRA)


def install_engine(target, cancelled=lambda:False, log=print):
    """Download the pinned upstream ZIP without requiring Git."""
    import tempfile
    import urllib.request
    import zipfile
    import stat
    from pathlib import PurePosixPath
    target=Path(target).expanduser().resolve()
    if (target/'src/core/engine.py').is_file():
        log('Engine already installed.');return
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise ValueError('Engine folder is not empty. Choose a new, empty folder in Engine & setup.')
    target.parent.mkdir(parents=True,exist_ok=True)
    def check_cancel():
        if cancelled():raise RuntimeError('Engine download cancelled.')
    with tempfile.TemporaryDirectory(prefix='.montage-download-',dir=target.parent) as temp:
        temp=Path(temp); archive=temp/'engine.zip'; extracted=temp/'engine';extracted.mkdir()
        url='https://codeload.github.com/RanaAhmadGulabi/mov3/zip/'+PIN
        log('Downloading the original mov3 engine…')
        req=urllib.request.Request(url,headers={'User-Agent':'Montagez'})
        with urllib.request.urlopen(req,timeout=30) as response, archive.open('wb') as out:
            size=0
            while True:
                check_cancel();chunk=response.read(65536)
                if not chunk:break
                size+=len(chunk)
                if size>64*1024*1024:raise ValueError('Engine download exceeds size limit.')
                out.write(chunk)
        check_cancel()
        with zipfile.ZipFile(archive) as z:
            entries=z.infolist()
            if len(entries)>10000 or sum(x.file_size for x in entries)>128*1024*1024:raise ValueError('Engine archive exceeds size limit.')
            for info in entries:
                check_cancel()
                name=info.filename; parts=PurePosixPath(name).parts
                if not parts or parts[0]!='mov3-'+PIN or '\\' in name or name.startswith('/') or any(x in ('.','..') or ':' in x for x in parts) or stat.S_ISLNK(info.external_attr>>16):
                    raise ValueError('Unexpected path in engine archive.')
                if len(parts)==1:continue
                dest=extracted.joinpath(*parts[1:])
                if info.is_dir():dest.mkdir(parents=True,exist_ok=True)
                else:
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(info) as source,dest.open('wb') as out:
                        shutil.copyfileobj(source,out)
        if not (extracted/'src/core/engine.py').is_file() or not (extracted/'config/settings.toml').is_file():raise ValueError('Downloaded archive does not contain the expected engine.')
        check_cancel()
        if target.exists():target.rmdir()
        extracted.rename(target)
    log('Engine downloaded successfully. Git is not required.')

def options(values):
    v = dict(EXTRA,**values)
    match = re.fullmatch(r'(\d+)[xX](\d+)', v['resolution'].strip())
    if not match: raise ValueError('Resolution must be WIDTHxHEIGHT.')
    w,h = map(int, match.groups())
    if min(w,h)<16 or max(w,h)>7680 or w%2 or h%2: raise ValueError('Resolution dimensions must be even and between 16 and 7680.')
    v['resolution'] = [w,h]
    for k in ('fps','crf','min_media_files','threads','audio_bitrate'): v[k] = int(v[k])
    for k in ('min_clip_duration','max_clip_duration','overlap_duration','soft_budget_tolerance','effect_probability','pan_amount','volume','audio_fade_in','audio_fade_out'): v[k] = float(v[k])
    import math
    if not all(math.isfinite(x) for x in v.values() if isinstance(x,float)): raise ValueError('Numeric values must be finite.')
    if not 1 <= v['fps'] <= 120 or not 0 <= v['crf'] <= 51 or v['min_media_files']<1: raise ValueError('Invalid FPS, CRF or minimum media count.')
    if not 0.1 <= v['min_clip_duration'] <= v['max_clip_duration'] <= 3600: raise ValueError('Clip duration must be 0.1–3600 seconds; minimum cannot exceed maximum.')
    if not 0 <= v['overlap_duration'] < v['min_clip_duration']: raise ValueError('Overlap must be shorter than the minimum clip.')
    for k in ('soft_budget_tolerance','effect_probability','pan_amount'):
        if not 0<=v[k]<=1: raise ValueError(k+' must be between 0 and 1.')
    for k,allowed in {'montage_mode':('fit','trim','legacy'),'mode':('fast','quality'),'codec':('libx264','h264_nvenc','h264_amf'),'preset':('ultrafast','superfast','veryfast','faster','fast','medium','slow','slower','veryslow'),'selection_mode':('sequential','random'),'log_level':('DEBUG','INFO','WARNING','ERROR')}.items():
        if v[k] not in allowed: raise ValueError('Unsupported '+k)
    if not 1<=v['threads']<=32 or v['audio_bitrate'] not in (96,128,160,192,256,320) or not 0<=v['volume']<=300 or not 0<=v['audio_fade_in']<=60 or not 0<=v['audio_fade_out']<=60:raise ValueError('Invalid audio or thread settings.')
    if v['framing'] not in ('contain','cover','stretch') or v['background'] not in ('black','white','gray','navy'):raise ValueError('Invalid framing or background.')
    return v

def media_files(folder):
    return sorted((p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in MEDIA),key=natural_key)

def launch_kwargs():
    return {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {'start_new_session':True}

class App(ExtraMixin, EditorMixin, tk.Tk):
    def __init__(self):
        super().__init__(); self.title('Montagez — Audio to video'); self.geometry(f'{min(1120,self.winfo_screenwidth()-60)}x{min(780,self.winfo_screenheight()-100)}'); self.minsize(560,400); self._undo=[]; self._redo=[]; self._pages=[]; self.palette=theme(self)
        self.jobs=[]; self.events=queue.Queue(); self.process=None; self.running=False; self.stop=threading.Event(); self.guard=threading.Lock()
        self.engine=tk.StringVar(value=str(ENGINE)); self.output=tk.StringVar(value=str(Path.home()/'Videos'/'Montage')); self.vars={k:(tk.BooleanVar(value=v) if isinstance(v,bool) else tk.StringVar(value=v)) for k,v in DEFAULT.items()}
        self.status=tk.StringVar(value='Ready'); self.progress=tk.DoubleVar(); self.build(); self.protocol('WM_DELETE_WINDOW',self.close); self.after(100,self.poll)
    def build(self):
        outer=ttk.Frame(self,padding=8);outer.pack(fill='both',expand=True)
        header=ttk.Frame(outer);header.pack(fill='x',pady=(0,5))
        ttk.Label(header,text='Montagez',style='Title.TLabel').pack(side='left')
        ttk.Label(header,text='  Audio → video studio',style='Muted.TLabel').pack(side='left')
        self.theme_choice=tk.StringVar(value='Light')
        theme_box=ttk.Combobox(header,textvariable=self.theme_choice,values=('Light','Dark'),width=7,state='readonly');theme_box.pack(side='right')
        theme_box.bind('<<ComboboxSelected>>',lambda e:self.change_theme())
        # Footer is allocated before the expanding notebook; it remains reachable.
        controls=ttk.Frame(outer);controls.pack(side='bottom',fill='x',pady=(5,0))
        self.startbtn=ttk.Button(controls,text='Render queue',style='Accent.TButton',command=self.start);self.startbtn.pack(side='left')
        self.cancelbtn=ttk.Button(controls,text='Cancel',command=self.cancel,state='disabled');self.cancelbtn.pack(side='left',padx=4)
        ttk.Progressbar(controls,variable=self.progress,maximum=100,length=90).pack(side='right',padx=4)
        ttk.Label(controls,textvariable=self.status,style='Muted.TLabel',width=26,anchor='w').pack(side='left',padx=4,fill='x',expand=True)
        tabs=ttk.Notebook(outer);tabs.pack(fill='both',expand=True);self.tabs=tabs
        def page(label):
            frame=ScrollPage(tabs);self._pages.append(frame);tabs.add(frame,text=label);return frame.body
        jobs=page('Media');settings=page('Video');audio=page('Audio');setup=page('Setup')
        logframe=ttk.Frame(tabs,padding=8);tabs.add(logframe,text='Logs')
        menu=tk.Menu(self);self.configure(menu=menu)
        file=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Project',menu=file)
        for label,cmd in [('Open project',self.load),('Save project',self.save),('Check files',self.check_project),('Export timeline CSV',self.export_plan),('Open output folder',self.open_output)]:file.add_command(label=label,command=cmd)
        edit=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Edit',menu=edit)
        for label,cmd in [('Undo',self.undo),('Redo',self.redo),('Duplicate audio job',self.duplicate_job),('Copy sequence to all jobs',self.copy_sequence),('Select all clips',self.select_all_clips)]:edit.add_command(label=label,command=cmd)
        render=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Render',menu=render);render.add_command(label='Render selected jobs',command=lambda:self.start('selected'));render.add_command(label='Render failed jobs',command=lambda:self.start('failed'));render.add_command(label='Render all',command=self.start)
        self.bind('<Control-s>',lambda e:self.save());self.bind('<Control-o>',lambda e:self.load());self.bind('<Control-z>',lambda e:self.undo());self.bind('<Control-y>',lambda e:self.redo())
        self.build_editor(jobs)
        self.pathrow(jobs,'Output folder',self.output,lambda:self.browse(self.output))
        tools=ttk.Frame(jobs); tools.pack(fill='x',pady=4)
        for label,cmd in [('Save project',self.save),('Open project',self.load),('Open output',self.open_output)]: ttk.Button(tools,text=label,command=cmd).pack(side='left',padx=3)
        presets=ttk.LabelFrame(settings,text='Quick export presets',padding=5);presets.pack(fill='x',pady=5)
        toolbar(presets,[(name,lambda n=name:self.preset(n)) for name in PRESETS],3)
        settings_columns=ttk.Frame(settings);settings_columns.pack(fill='both',expand=True)
        left=ttk.Frame(settings_columns); left.pack(side='left',fill='both',expand=True,anchor='n'); right=ttk.Frame(settings_columns); right.pack(side='left',fill='both',expand=True,anchor='n')
        fields=[('montage_mode','Montage style',('fit','trim','legacy')),('resolution','Resolution',('1920x1080','1280x720','854x480','1080x1920','720x1280','1080x1080')),('fps','FPS',('24','25','30','50','60')),('mode','Mode',('fast','quality')),('codec','Encoder',('libx264','h264_nvenc','h264_amf')),('preset','CPU preset',('ultrafast','superfast','veryfast','faster','fast','medium','slow','slower','veryslow')),('crf','CRF (lower = better)',None),('min_clip_duration','Minimum clip (seconds)',None),('max_clip_duration','Maximum clip (seconds)',None),('selection_mode','Media order',('sequential','random')),('overlap_duration','Overlap (seconds)',None),('soft_budget_tolerance','Duration smoothing (0–1)',None),('effect_probability','Effect probability (0–1)',None),('pan_amount','Pan amount (0–1)',None),('min_media_files','Recommended media count',None),('log_level','Log level',('DEBUG','INFO','WARNING','ERROR'))]
        for i,(k,label,choices) in enumerate(fields):
            parent=left if i<8 else right; row=ttk.Frame(parent); row.pack(fill='x',pady=3); ttk.Label(row,text=label,width=28).pack(side='left'); widget=ttk.Combobox(row,textvariable=self.vars[k],values=choices,state='normal' if k in ('resolution','fps') else 'readonly',width=17) if choices else ttk.Entry(row,textvariable=self.vars[k],width=20); widget.pack(side='left',fill='x',expand=True)
        for k,label in [('anti_consecutive','Avoid consecutive duplicates'),('effects','Motion effects'),('transitions','Transitions (quality mode)'),('allow_reuse','Allow media reuse / shortage'),('metrics','Save JSON render report')]: ttk.Checkbutton(left if k in ('anti_consecutive','effects','transitions') else right,text=label,variable=self.vars[k]).pack(anchor='w',pady=3)
        ttk.Label(right,text='fit: use every clip and adjust speed to narration.\ntrim: keep chosen speed, trim or repeat as needed.\nlegacy: original mov3 random/short-clip effects.\nFit and trim use clean cuts; original clip audio is muted.',wraplength=400).pack(anchor='w',pady=4)
        ttk.Button(right,text='Restore defaults',command=lambda:[self.vars[k].set(v) for k,v in DEFAULT.items()]).pack(anchor='w',pady=4)
        self.pathrow(setup,'mov3 source folder',self.engine,lambda:self.browse(self.engine)); ttk.Label(setup,text='Choose an existing mov3 checkout or download the pinned upstream revision.\nSetup installs FFmpeg, ffprobe and the engine automatically. Git is not needed.\nInternet is needed only for installation. Rendering is local.').pack(anchor='w',pady=8)
        ttk.Button(setup,text='Install engine and FFmpeg',command=self.install).pack(anchor='w',pady=3); ttk.Button(setup,text='Check dependencies',command=self.check).pack(anchor='w',pady=3)
        extra_video=ttk.LabelFrame(right,text='Framing and performance (fit / trim)',padding=5);extra_video.pack(fill='x',pady=5)
        for key,label,choices in [('framing','Framing',('contain','cover','stretch')),('background','Padding color',('black','white','gray','navy')),('threads','CPU threads',('1','2','4','8','16','32'))]:
            row=ttk.Frame(extra_video);row.pack(fill='x');ttk.Label(row,text=label,width=18).pack(side='left');ttk.Combobox(row,textvariable=self.vars[key],values=choices,state='readonly',width=12).pack(side='left')
        ttk.Label(audio,text='Narration processing',style='Title.TLabel').pack(anchor='w',pady=8)
        ttk.Label(audio,text='Optional audio adjustments for fit and trim. Defaults preserve the original narration level and timing.',wraplength=500).pack(anchor='w')
        for key,label in [('audio_bitrate','AAC bitrate (kbps)'),('volume','Volume (%)'),('audio_fade_in','Fade in (seconds)'),('audio_fade_out','Fade out (seconds)')]:
            row=ttk.Frame(audio);row.pack(fill='x',pady=5);ttk.Label(row,text=label,width=22).pack(side='left')
            if key=='audio_bitrate':ttk.Combobox(row,textvariable=self.vars[key],values=('96','128','160','192','256','320'),state='readonly',width=12).pack(side='left')
            else:ttk.Entry(row,textvariable=self.vars[key],width=12).pack(side='left')
        ttk.Checkbutton(audio,text='Normalize narration loudness (approximately −16 LUFS)',variable=self.vars['normalize']).pack(anchor='w',pady=6)
        toolbar(logframe,[('Save log',self.save_log),('Clear log',self.clear_log),('Open output',self.open_output)],3)
        textframe=ttk.Frame(logframe);textframe.grid(row=1,column=0,columnspan=3,sticky='nsew');logframe.rowconfigure(1,weight=1)
        self.log=tk.Text(textframe,height=5,wrap='word',state='disabled',background=self.palette['panel'],foreground=self.palette['text']);scroll=ttk.Scrollbar(textframe,command=self.log.yview);self.log.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.log.pack(side='left',fill='both',expand=True)
    def change_theme(self):
        self.palette=theme(self,self.theme_choice.get())
        for page in self._pages:page.canvas.configure(background=self.palette['bg'])
        self.log.configure(background=self.palette['panel'],foreground=self.palette['text'])
    def pathrow(self,parent,label,var,command):
        row=ttk.Frame(parent); row.pack(fill='x',pady=4); ttk.Label(row,text=label,width=20).pack(side='left'); ttk.Entry(row,textvariable=var).pack(side='left',fill='x',expand=True); ttk.Button(row,text='Browse',command=command).pack(side='left',padx=4)
    def browse(self,var):
        d=filedialog.askdirectory()
        if d: var.set(d)
    def batch(self):
        if self.running:return
        a=filedialog.askdirectory(title='Audio directory')
        if not a:return
        m=filedialog.askdirectory(title='Media root (subfolder matching each audio name)')
        if m:
            self.checkpoint()
            for p in sorted(Path(a).iterdir(),key=natural_key):
                if p.is_file() and p.suffix.lower() in AUDIO:self.jobs.append(dict(audio=str(p.resolve()),media=str(Path(m)/p.stem),state='Queued'))
            self.refresh()
    def remove(self):
        if self.running:return
        self.checkpoint()
        for i in sorted(map(int,self.tree.selection()),reverse=True):del self.jobs[i]
        self.refresh()
    def move(self,delta):
        if self.running or len(self.tree.selection())!=1:return
        i=int(self.tree.selection()[0]); n=i+delta
        if 0<=n<len(self.jobs):self.checkpoint();self.jobs[i],self.jobs[n]=self.jobs[n],self.jobs[i];self.refresh(n)
    def save(self):
        p=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('Montage project','*.json')])
        if p:
            try:Path(p).write_text(json.dumps({'jobs':self.jobs,'settings':{k:v.get() for k,v in self.vars.items()},'output':self.output.get(),'engine':self.engine.get()},indent=2),encoding='utf-8')
            except OSError as e:messagebox.showerror('Save error',str(e))
    def load(self):
        if self.running:return
        p=filedialog.askopenfilename(filetypes=[('Montage project','*.json')])
        if not p:return
        try:
            d=json.loads(Path(p).read_text(encoding='utf-8')); settings=dict(DEFAULT,**d['settings']);options(settings); jobs=[dict(audio=str(j['audio']),media=str(j['media']),state='Queued',**({'clips':[dict(c) for c in j['clips']]} if 'clips' in j else {})) for j in d['jobs']]; self.checkpoint();self.jobs=jobs
            for k in self.vars:self.vars[k].set(settings[k])
            self.output.set(d['output']);self.engine.set(d.get('engine',str(ENGINE)));self.refresh()
        except Exception as e:messagebox.showerror('Invalid project',str(e))
    def open_output(self):
        try:
            p=Path(self.output.get()).resolve();p.mkdir(parents=True,exist_ok=True)
            if os.name=='nt':os.startfile(str(p))
            else:subprocess.Popen(['xdg-open',str(p)])
        except OSError as e:messagebox.showerror('Open folder',str(e))
    def check(self):
        import importlib.util
        checks={'FFmpeg + ffprobe + libx264':bool(ffmpeg_setup.find(DATA))};checks.update({x:importlib.util.find_spec(x) is not None for x in ('toml','colorama')});checks['mov3 source']=(Path(self.engine.get())/'src/core/engine.py').is_file();messagebox.showinfo('Dependencies','\n'.join(f'{k}: {"OK" if v else "Missing"}' for k,v in checks.items()))
    def begin(self):
        if self.running:return False
        self.running=True;self.stop.clear();self.startbtn.configure(state='disabled');self.cancelbtn.configure(state='normal');self.progress.set(0);return True
    def run_process(self,cmd):
        with self.guard:
            if self.stop.is_set():return -1
            self.process=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',bufsize=1,**launch_kwargs()); p=self.process
        try:
            for line in p.stdout:
                line=line.rstrip(); self.events.put(('log',line)); m=re.match(r'@PROGRESS (\d+(?:\.\d+)?) (.*)',line)
                if m:self.events.put(('progress',(float(m[1]),m[2])))
            return p.wait()
        finally:
            with self.guard:self.process=None
    def install(self):
        if self.running:return
        target=Path(self.engine.get()).expanduser().resolve()
        if not messagebox.askyesno('Install engine','Set up mov3 and FFmpeg with libx264? Internet access is needed only if components are missing.'):return
        if not self.begin():return
        def task():
            try:
                ffmpeg_setup.install(DATA,self.stop.is_set,lambda msg:self.events.put(('log',msg)))
                if not (target/'src/core/engine.py').is_file():
                    install_engine(target,self.stop.is_set,lambda msg:self.events.put(('log',msg)))
                if self.stop.is_set():raise RuntimeError('Engine setup cancelled.')
                if not FROZEN and self.run_process([sys.executable,'-m','pip','install','toml>=0.10.2','colorama>=0.4.6']):raise RuntimeError('Python dependency installation failed')
                self.events.put(('log','Engine setup completed.'))
            except Exception as e:
                self.events.put(('log','Engine setup failed: '+str(e)))
                if not self.stop.is_set():self.events.put(('error','Engine setup failed: '+str(e)))
            finally:self.events.put(('done',None))
        threading.Thread(target=task,daemon=True).start()
    def start(self,scope='all'):
        if self.running:return
        try:
            cfg=options({k:v.get() for k,v in self.vars.items()}); eng=Path(self.engine.get()).expanduser().resolve();out=Path(self.output.get()).expanduser().resolve()
            indices=list(range(len(self.jobs))) if scope=='all' else (list(map(int,self.tree.selection())) if scope=='selected' else [i for i,j in enumerate(self.jobs) if j.get('state')=='Failed'])
            if not indices:raise ValueError('No audio jobs to render for this selection.')
            if cfg['montage_mode']=='legacy' and not (eng/'src/core/engine.py').is_file():raise ValueError('Install or select the mov3 engine first.')
            if not ffmpeg_setup.find(DATA):raise ValueError('FFmpeg with libx264 is missing. Open Engine & setup and click Install engine and FFmpeg.')
            out.mkdir(parents=True,exist_ok=True)
            for i in indices:
                j=self.jobs[i]
                if not Path(j['audio']).is_file():raise ValueError('Missing audio: '+j['audio'])
                selected=clips_for(j,[] if 'clips' in j else media_files(j['media']))
                for clip in selected:validate_clip(clip)
                count=len(selected)
                if not count:raise ValueError('Add videos or images for '+Path(j['audio']).name)
                if cfg['montage_mode']=='legacy' and count<cfg['min_media_files'] and not cfg['allow_reuse']:raise ValueError('Too few media files in '+j['media'])
        except Exception as e:messagebox.showerror('Cannot start',str(e));return
        if not self.begin():return
        import copy
        jobs=[(i,copy.deepcopy(self.jobs[i])) for i in indices]
        def task():
            import tempfile
            try:
                for i,j in jobs:
                    if self.stop.is_set():break
                    self.events.put(('state',(i,'Rendering'))); self.events.put(('progress',(0,f'Job {i+1}/{len(jobs)}')))
                    try:
                        with tempfile.TemporaryDirectory(prefix='montage-job-') as temp:
                            spec=Path(temp)/'job.json';spec.write_text(json.dumps(dict(engine=str(eng),output=str(out),settings=cfg,audio=j['audio'],media=j['media'],**({'clips':j['clips']} if 'clips' in j else {}))),encoding='utf-8'); code=self.run_process([str(Path(sys.executable).with_name('MontagezWorker.exe' if os.name=='nt' else 'MontagezWorker')), '--worker', str(spec)] if FROZEN else [sys.executable,'-u',str(ROOT/'worker.py'),str(spec)])
                        state='Cancelled' if self.stop.is_set() else ('Completed' if code==0 else 'Failed')
                    except Exception as e:self.events.put(('log',str(e)));state='Failed'
                    self.events.put(('state',(i,state)))
            finally:self.events.put(('done',None))
        threading.Thread(target=task,daemon=True).start()
    def cancel(self):
        self.stop.set()
        with self.guard:
            p=self.process
            if p and p.poll() is None:
                try:
                    if os.name=='nt':subprocess.Popen(['taskkill','/PID',str(p.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
                    else:os.killpg(p.pid,signal.SIGKILL)
                except OSError:pass
        self.status.set('Cancelling…')
    def close(self):
        if self.running:
            if not messagebox.askyesno('Quit','Cancel active work and close?'):return
            self.cancel()
        self.destroy()
    def poll(self):
        try:
            while True:
                kind,data=self.events.get_nowait()
                if kind=='log':self.log.configure(state='normal');self.log.insert('end',data+'\n');self.log.see('end');self.log.configure(state='disabled')
                elif kind=='progress':self.progress.set(data[0]);self.status.set(data[1])
                elif kind=='state':i,state=data;self.jobs[i]['state']=state;self.refresh()
                elif kind in ('media_meta','media_preview'):self.media_event(kind,data)
                elif kind=='error':messagebox.showerror('Setup error',data)
                elif kind=='done':self.running=False;self.startbtn.configure(state='normal');self.cancelbtn.configure(state='disabled');self.status.set('Cancelled' if self.stop.is_set() else 'Ready — see queue and log');self.refresh_durations()
        except queue.Empty:pass
        self.after(100,self.poll)

if __name__=='__main__':App().mainloop()
