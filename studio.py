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

ROOT = Path(__file__).resolve().parent
FROZEN = bool(getattr(sys, 'frozen', False))
DATA = Path(os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_DATA_HOME') or (Path.home() / '.local' / 'share')) / 'OpenMuktiMontage'
ENGINE = DATA / 'mov3'
AUDIO = ('.mp3', '.wav', '.flac', '.m4a', '.ogg')
MEDIA = ('.jpg', '.jpeg', '.png', '.bmp', '.webp', '.mp4', '.mov', '.avi', '.mkv', '.webm')
PIN = '9b7cfb376288334d8b09ee9a004aa3e700617492'
DEFAULT = dict(montage_mode='fit', resolution='1920x1080', fps='30', mode='fast', min_clip_duration='3', max_clip_duration='8', codec='libx264', preset='fast', crf='23', selection_mode='sequential', overlap_duration='0.5', soft_budget_tolerance='0.25', anti_consecutive=True, effects=True, effect_probability='0.75', pan_amount='0.10', transitions=True, allow_reuse=True, min_media_files='3', metrics=True, log_level='INFO')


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
    v = dict(values)
    match = re.fullmatch(r'(\d+)[xX](\d+)', v['resolution'].strip())
    if not match: raise ValueError('Resolution must be WIDTHxHEIGHT.')
    w,h = map(int, match.groups())
    if min(w,h)<16 or max(w,h)>7680 or w%2 or h%2: raise ValueError('Resolution dimensions must be even and between 16 and 7680.')
    v['resolution'] = [w,h]
    for k in ('fps','crf','min_media_files'): v[k] = int(v[k])
    for k in ('min_clip_duration','max_clip_duration','overlap_duration','soft_budget_tolerance','effect_probability','pan_amount'): v[k] = float(v[k])
    import math
    if not all(math.isfinite(x) for x in v.values() if isinstance(x,float)): raise ValueError('Numeric values must be finite.')
    if not 1 <= v['fps'] <= 120 or not 0 <= v['crf'] <= 51 or v['min_media_files']<1: raise ValueError('Invalid FPS, CRF or minimum media count.')
    if not 0.1 <= v['min_clip_duration'] <= v['max_clip_duration'] <= 3600: raise ValueError('Clip duration must be 0.1–3600 seconds; minimum cannot exceed maximum.')
    if not 0 <= v['overlap_duration'] < v['min_clip_duration']: raise ValueError('Overlap must be shorter than the minimum clip.')
    for k in ('soft_budget_tolerance','effect_probability','pan_amount'):
        if not 0<=v[k]<=1: raise ValueError(k+' must be between 0 and 1.')
    for k,allowed in {'montage_mode':('fit','trim','legacy'),'mode':('fast','quality'),'codec':('libx264','h264_nvenc','h264_amf'),'preset':('ultrafast','superfast','veryfast','faster','fast','medium','slow','slower','veryslow'),'selection_mode':('sequential','random'),'log_level':('DEBUG','INFO','WARNING','ERROR')}.items():
        if v[k] not in allowed: raise ValueError('Unsupported '+k)
    return v

def media_files(folder):
    return sorted((p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in MEDIA),key=natural_key)

def launch_kwargs():
    return {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {'start_new_session':True}

class App(tk.Tk):
    def __init__(self):
        super().__init__(); self.title('Montagez'); self.geometry('1050x740'); self.minsize(720,520)
        self.jobs=[]; self.events=queue.Queue(); self.process=None; self.running=False; self.stop=threading.Event(); self.guard=threading.Lock()
        self.engine=tk.StringVar(value=str(ENGINE)); self.output=tk.StringVar(value=str(Path.home()/'Videos'/'Montage')); self.vars={k:(tk.BooleanVar(value=v) if isinstance(v,bool) else tk.StringVar(value=v)) for k,v in DEFAULT.items()}
        self.status=tk.StringVar(value='Ready'); self.progress=tk.DoubleVar(); self.build(); self.protocol('WM_DELETE_WINDOW',self.close); self.after(100,self.poll)
    def build(self):
        outer=ttk.Frame(self,padding=12); outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='Montagez',font=('TkDefaultFont',19,'bold')).pack(anchor='w'); ttk.Label(outer,text='Offline audio-to-video automation • powered by mov3').pack(anchor='w',pady=(0,8))
        tabs=ttk.Notebook(outer); tabs.pack(fill='both',expand=True)
        jobs=ttk.Frame(tabs,padding=8); settings=ttk.Frame(tabs,padding=8); setup=ttk.Frame(tabs,padding=8); tabs.add(jobs,text='Queue'); tabs.add(settings,text='Render settings'); tabs.add(setup,text='Engine & setup')
        self.tree=ttk.Treeview(jobs,columns=('audio','media','state'),show='headings',selectmode='extended',height=9)
        for col,title,width in [('audio','Audio file',280),('media','Media folder',350),('state','Status',120)]: self.tree.heading(col,text=title); self.tree.column(col,width=width)
        self.tree.pack(fill='both',expand=True)
        bar=ttk.Frame(jobs); bar.pack(fill='x',pady=6)
        for label,cmd in [('Add audio + media',self.add),('Add batch folders',self.batch),('Change media folder',self.change),('Arrange clips',self.arrange),('Remove',self.remove),('Move up',lambda:self.move(-1)),('Move down',lambda:self.move(1))]: ttk.Button(bar,text=label,command=cmd).pack(side='left',padx=2)
        ttk.Label(jobs,text='Arrange clips: reorder individual videos, set trim points and relative playback speed.').pack(anchor='w')
        self.pathrow(jobs,'Output folder',self.output,lambda:self.browse(self.output))
        tools=ttk.Frame(jobs); tools.pack(fill='x',pady=4)
        for label,cmd in [('Save project',self.save),('Open project',self.load),('Open output',self.open_output)]: ttk.Button(tools,text=label,command=cmd).pack(side='left',padx=3)
        left=ttk.Frame(settings); left.pack(side='left',fill='both',expand=True,anchor='n'); right=ttk.Frame(settings); right.pack(side='left',fill='both',expand=True,anchor='n')
        fields=[('montage_mode','Montage style',('fit','trim','legacy')),('resolution','Resolution',('1920x1080','1280x720','854x480','1080x1920','720x1280','1080x1080')),('fps','FPS',('24','25','30','50','60')),('mode','Mode',('fast','quality')),('codec','Encoder',('libx264','h264_nvenc','h264_amf')),('preset','CPU preset',('ultrafast','superfast','veryfast','faster','fast','medium','slow','slower','veryslow')),('crf','CRF (lower = better)',None),('min_clip_duration','Minimum clip (seconds)',None),('max_clip_duration','Maximum clip (seconds)',None),('selection_mode','Media order',('sequential','random')),('overlap_duration','Overlap (seconds)',None),('soft_budget_tolerance','Duration smoothing (0–1)',None),('effect_probability','Effect probability (0–1)',None),('pan_amount','Pan amount (0–1)',None),('min_media_files','Recommended media count',None),('log_level','Log level',('DEBUG','INFO','WARNING','ERROR'))]
        for i,(k,label,choices) in enumerate(fields):
            parent=left if i<8 else right; row=ttk.Frame(parent); row.pack(fill='x',pady=3); ttk.Label(row,text=label,width=28).pack(side='left'); widget=ttk.Combobox(row,textvariable=self.vars[k],values=choices,state='normal' if k in ('resolution','fps') else 'readonly',width=17) if choices else ttk.Entry(row,textvariable=self.vars[k],width=20); widget.pack(side='left',fill='x',expand=True)
        for k,label in [('anti_consecutive','Avoid consecutive duplicates'),('effects','Motion effects'),('transitions','Transitions (quality mode)'),('allow_reuse','Allow media reuse / shortage'),('metrics','Save JSON render report')]: ttk.Checkbutton(left if k in ('anti_consecutive','effects','transitions') else right,text=label,variable=self.vars[k]).pack(anchor='w',pady=3)
        ttk.Label(right,text='fit: use every clip and adjust speed to narration.\ntrim: keep chosen speed, trim or repeat as needed.\nlegacy: original mov3 random/short-clip effects.\nFit and trim use clean cuts; original clip audio is muted.',wraplength=400).pack(anchor='w',pady=4)
        ttk.Button(right,text='Restore defaults',command=lambda:[self.vars[k].set(v) for k,v in DEFAULT.items()]).pack(anchor='w',pady=4)
        self.pathrow(setup,'mov3 source folder',self.engine,lambda:self.browse(self.engine)); ttk.Label(setup,text='Choose an existing mov3 checkout or download the pinned upstream revision.\nSetup installs FFmpeg, ffprobe and the engine automatically. Git is not needed.\nInternet is needed only for installation. Rendering is local.').pack(anchor='w',pady=8)
        ttk.Button(setup,text='Install engine and FFmpeg',command=self.install).pack(anchor='w',pady=3); ttk.Button(setup,text='Check dependencies',command=self.check).pack(anchor='w',pady=3)
        controls=ttk.Frame(outer); controls.pack(fill='x',pady=6); self.startbtn=ttk.Button(controls,text='Render queue',command=self.start); self.startbtn.pack(side='left'); self.cancelbtn=ttk.Button(controls,text='Cancel',command=self.cancel,state='disabled'); self.cancelbtn.pack(side='left',padx=6); ttk.Label(controls,textvariable=self.status).pack(side='left',padx=8)
        ttk.Progressbar(outer,variable=self.progress,maximum=100).pack(fill='x'); logframe=ttk.Frame(outer); logframe.pack(fill='both',expand=True,pady=(6,0)); self.log=tk.Text(logframe,height=9,wrap='word',state='disabled'); scroll=ttk.Scrollbar(logframe,command=self.log.yview); self.log.configure(yscrollcommand=scroll.set); scroll.pack(side='right',fill='y'); self.log.pack(side='left',fill='both',expand=True)
    def pathrow(self,parent,label,var,command):
        row=ttk.Frame(parent); row.pack(fill='x',pady=4); ttk.Label(row,text=label,width=20).pack(side='left'); ttk.Entry(row,textvariable=var).pack(side='left',fill='x',expand=True); ttk.Button(row,text='Browse',command=command).pack(side='left',padx=4)
    def browse(self,var):
        d=filedialog.askdirectory()
        if d: var.set(d)
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i,j in enumerate(self.jobs): self.tree.insert('', 'end',iid=str(i),values=(j['audio'],j['media'] if 'clips' not in j else f'{len(j["clips"])} arranged clips',j.get('state','Queued')))
    def add(self):
        if self.running:return
        files=filedialog.askopenfilenames(filetypes=[('Audio',' '.join('*'+s for s in AUDIO)),('All files','*')])
        if not files:return
        folder=filedialog.askdirectory(title='Choose media folder for selected audio files')
        if folder:
            for f in files:self.jobs.append(dict(audio=f,media=folder,state='Queued'))
            self.refresh()
    def batch(self):
        if self.running:return
        a=filedialog.askdirectory(title='Audio directory')
        if not a:return
        m=filedialog.askdirectory(title='Media root (subfolder matching each audio name)')
        if m:
            for p in sorted(Path(a).iterdir()):
                if p.is_file() and p.suffix.lower() in AUDIO:self.jobs.append(dict(audio=str(p),media=str(Path(m)/p.stem),state='Queued'))
            self.refresh()
    def change(self):
        if self.running:return
        ids=self.tree.selection()
        if not ids:return
        d=filedialog.askdirectory()
        if d:
            for i in ids:
                self.jobs[int(i)]['media']=d;self.jobs[int(i)].pop('clips',None)
            self.refresh()
    def arrange(self):
        if self.running:return
        ids=self.tree.selection()
        if len(ids)!=1:messagebox.showinfo('Arrange clips','Select one audio job first.');return
        job=self.jobs[int(ids[0])]
        try:items=clips_for(job,[] if 'clips' in job else media_files(job['media']))
        except OSError:items=[]
        dialog=tk.Toplevel(self);dialog.title('Arrange clips • '+Path(job['audio']).name);dialog.geometry('850x520');dialog.transient(self);dialog.grab_set()
        frame=ttk.Frame(dialog,padding=10);frame.pack(fill='both',expand=True)
        tree=ttk.Treeview(frame,columns=('file','start','end','speed'),show='headings',selectmode='browse')
        for col,label,width in [('file','Clip file (top to bottom)',460),('start','Start (s)',90),('end','End (s)',90),('speed','Speed',90)]:tree.heading(col,text=label);tree.column(col,width=width)
        tree.pack(fill='both',expand=True)
        def refresh(select=None):
            tree.delete(*tree.get_children())
            for i,c in enumerate(items):tree.insert('','end',iid=str(i),values=(c['path'],c.get('start',0),c.get('end') if c.get('end') is not None else 'Full',c.get('speed',1)))
            if select is not None and 0<=select<len(items):tree.selection_set(str(select));tree.see(str(select))
        def index():return int(tree.selection()[0]) if tree.selection() else None
        def add():
            names=filedialog.askopenfilenames(parent=dialog,filetypes=[('Media',' '.join('*'+x for x in MEDIA)),('All files','*')])
            items.extend(dict(path=p,start=0,end=None,speed=1) for p in names);refresh()
        def remove():
            i=index()
            if i is not None:items.pop(i);refresh(min(i,len(items)-1))
        def move(delta):
            i=index()
            if i is not None and 0<=i+delta<len(items):items[i],items[i+delta]=items[i+delta],items[i];refresh(i+delta)
        def edit():
            from tkinter import simpledialog
            i=index()
            if i is None:return
            c=items[i]
            value=simpledialog.askstring('Trim and speed','Start seconds, end seconds (blank = full), speed multiplier\nExample: 2, 12, 1.5\nIn Fit mode, speeds are adjusted proportionally to fit the narration.',initialvalue=f'{c.get("start",0)}, {c.get("end") or ""}, {c.get("speed",1)}',parent=dialog)
            if value is None:return
            try:
                a,b,d=(v.strip() for v in value.split(','));items[i]=validate_clip(dict(path=c['path'],start=float(a),end=float(b) if b else None,speed=float(d)));refresh(i)
            except Exception as e:messagebox.showerror('Invalid clip',str(e),parent=dialog)
        def sort():
            items.sort(key=lambda c:natural_key(c['path']));refresh()
        def save():
            if not items:messagebox.showerror('No clips','Add at least one clip.',parent=dialog);return
            job['clips']=items;self.refresh();dialog.destroy()
        bar=ttk.Frame(frame);bar.pack(fill='x',pady=8)
        for label,cmd in [('Add files',add),('Remove',remove),('Move up',lambda:move(-1)),('Move down',lambda:move(1)),('Sort by filename',sort),('Trim / speed',edit)]:ttk.Button(bar,text=label,command=cmd).pack(side='left',padx=2)
        ttk.Label(frame,text='Fit and trim modes follow this list exactly in sequential mode. Fit changes video speed; the narration is never sped up.').pack(anchor='w',pady=4)
        ttk.Button(frame,text='Save clip order',command=save).pack(anchor='e');refresh()
    def remove(self):
        if self.running:return
        for i in sorted(map(int,self.tree.selection()),reverse=True):del self.jobs[i]
        self.refresh()
    def move(self,delta):
        if self.running or len(self.tree.selection())!=1:return
        i=int(self.tree.selection()[0]); n=i+delta
        if 0<=n<len(self.jobs):self.jobs[i],self.jobs[n]=self.jobs[n],self.jobs[i];self.refresh();self.tree.selection_set(str(n))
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
            d=json.loads(Path(p).read_text(encoding='utf-8')); settings=dict(DEFAULT,**d['settings']);options(settings); jobs=[dict(audio=str(j['audio']),media=str(j['media']),state='Queued',**({'clips':[dict(c) for c in j['clips']]} if 'clips' in j else {})) for j in d['jobs']]; self.jobs=jobs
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
    def start(self):
        if self.running:return
        try:
            cfg=options({k:v.get() for k,v in self.vars.items()}); eng=Path(self.engine.get()).expanduser().resolve();out=Path(self.output.get()).expanduser().resolve()
            if not self.jobs:raise ValueError('Add at least one audio job.')
            if not (eng/'src/core/engine.py').is_file():raise ValueError('Install or select the mov3 engine first.')
            if not ffmpeg_setup.find(DATA):raise ValueError('FFmpeg with libx264 is missing. Open Engine & setup and click Install engine and FFmpeg.')
            out.mkdir(parents=True,exist_ok=True)
            for j in self.jobs:
                if not Path(j['audio']).is_file():raise ValueError('Missing audio: '+j['audio'])
                selected=clips_for(j,[] if 'clips' in j else media_files(j['media']))
                for clip in selected:validate_clip(clip)
                count=len(selected)
                if not count:raise ValueError('No supported media in '+j['media'])
                if cfg['montage_mode']=='legacy' and count<cfg['min_media_files'] and not cfg['allow_reuse']:raise ValueError('Too few media files in '+j['media'])
        except Exception as e:messagebox.showerror('Cannot start',str(e));return
        if not self.begin():return
        jobs=[dict(j) for j in self.jobs]
        def task():
            import tempfile
            try:
                for i,j in enumerate(jobs):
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
                elif kind=='error':messagebox.showerror('Setup error',data)
                elif kind=='done':self.running=False;self.startbtn.configure(state='normal');self.cancelbtn.configure(state='disabled');self.status.set('Cancelled' if self.stop.is_set() else 'Ready — see queue and log')
        except queue.Empty:pass
        self.after(100,self.poll)

if __name__=='__main__':App().mainloop()
