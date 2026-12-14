"""Montagez integrated audio and video workspace."""
import base64
import json
import os
import queue
import shutil
import subprocess
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from design import toolbar
from timeline import natural_key, clips_for, validate_clip, make_plan, IMAGES

AUDIO=('.mp3','.wav','.flac','.m4a','.ogg','.aac','.opus','.wma')
MEDIA=('.jpg','.jpeg','.png','.bmp','.webp','.mp4','.mov','.avi','.mkv','.webm','.m4v','.mpeg','.mpg','.mts','.m2ts')

def time_text(seconds):
    if seconds is None:return '—'
    h, rem=divmod(max(0,float(seconds)),3600);m,s=divmod(rem,60)
    return f'{int(h):02}:{int(m):02}:{s:05.2f}'

def parse_time(value):
    """Accept seconds, MM:SS, or HH:MM:SS."""
    value=str(value).strip()
    parts=value.split(':')
    if not 1<=len(parts)<=3:raise ValueError('Enter seconds or HH:MM:SS.')
    result=0
    import math
    for i,p in enumerate(parts):
        n=float(p)
        if not math.isfinite(n) or n<0 or (i>0 and n>=60) or (i<len(parts)-1 and not n.is_integer()):raise ValueError('Invalid time: '+value)
        result=result*60+n
    return result

def new_clip(path):
    return dict(path=str(Path(path).resolve()),start=0,end=None,speed=1)

def move_rows(items,selected,delta):
    ids=sorted(set(selected))
    if not ids or (delta<0 and ids[0]==0) or (delta>0 and ids[-1]==len(items)-1):return ids
    for i in (ids if delta<0 else reversed(ids)):
        items[i],items[i+delta]=items[i+delta],items[i]
    return [i+delta for i in ids]

def open_media(path):
    if os.name=='nt':os.startfile(str(path))
    else:subprocess.Popen(['xdg-open',str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

class EditorMixin:
    def build_editor(self,parent):
        self._display_job=None;self._durations={};self._pending=set();self._meta_tasks=queue.Queue();self._drag=None;self._preview_id=0
        self._meta_data=Path(os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_DATA_HOME') or (Path.home()/'.local'/'share'))/'OpenMuktiMontage'
        threading.Thread(target=self._meta_worker,daemon=True).start()
        # Independent narration and video controls on one screen.
        upper=ttk.LabelFrame(parent,text='1  Narration / audio jobs',padding=6);upper.pack(fill='x',pady=(0,5))
        audio_bar=ttk.Frame(upper);audio_bar.pack(fill='x')
        toolbar(audio_bar,[('Add audio…',self.add),('Replace audio…',self.replace_audio),('Listen',self.listen_audio),('Remove job',self.remove),('Batch folders…',self.batch),('Duplicate job',self.duplicate_job),('Move up',lambda:self.move(-1)),('Move down',lambda:self.move(1))])
        af=ttk.Frame(upper);af.pack(fill='x',pady=(4,0))
        self.tree=ttk.Treeview(af,columns=('audio','duration','count','state'),show='headings',selectmode='extended',height=3)
        for col,title,width,stretch in [('audio','Narration file',230,True),('duration','Duration',105,False),('count','Media',70,False),('state','Status',100,False)]:
            self.tree.heading(col,text=title);self.tree.column(col,width=width,stretch=stretch)
        scroll=ttk.Scrollbar(af,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.tree.pack(fill='x')
        self.tree.bind('<<TreeviewSelect>>',lambda e:self._show_job())
        self.tree.bind('<Double-1>',lambda e:self.replace_audio())
        self.audio_detail=tk.StringVar(value='Add an audio file to begin.');ttk.Label(upper,textvariable=self.audio_detail,wraplength=500).pack(anchor='w')
        media=ttk.LabelFrame(parent,text='2  Video and image sequence',padding=6);media.pack(fill='both',expand=True,pady=(0,5))
        bar=ttk.Frame(media);bar.pack(fill='x')
        toolbar(bar,[('Add videos / images…',self.add_clips),('Add folder…',self.add_clip_folder),('Replace…',self.replace_clip),('Remove',self.remove_clips),('Move up',lambda:self.move_clips(-1)),('Move down',lambda:self.move_clips(1)),('Sort by filename',self.sort_clips),('Duplicate clips',self.duplicate_clips)])
        table=ttk.Frame(media);table.pack(fill='both',expand=True,pady=4)
        self.clip_tree=ttk.Treeview(table,columns=('name','length','start','end','speed','output'),show='headings',selectmode='extended',height=5)
        for col,label,width,stretch in [('name','Clip — drag to reorder',170,True),('length','Source',83,False),('start','Start',83,False),('end','End',83,False),('speed','Speed',65,False),('output','Fit / output',100,False)]:
            self.clip_tree.heading(col,text=label);self.clip_tree.column(col,width=width,stretch=stretch)
        sb=ttk.Scrollbar(table,command=self.clip_tree.yview);self.clip_tree.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');self.clip_tree.pack(fill='both',expand=True)
        self.clip_tree.bind('<<TreeviewSelect>>',lambda e:self._select_clip())
        self.clip_tree.bind('<ButtonPress-1>',self._drag_start,add='+');self.clip_tree.bind('<ButtonRelease-1>',self._drag_end,add='+')
        self.clip_tree.bind('<Delete>',lambda e:self.remove_clips())
        self.clip_tree.bind('<Double-1>',lambda e:self.preview_clip())
        edit=ttk.Frame(media);edit.pack(fill='x')
        self.clip_start=tk.StringVar(value='0');self.clip_end=tk.StringVar();self.clip_speed=tk.StringVar(value='1.0')
        for title,var in [('Start',self.clip_start),('End (blank = full)',self.clip_end),('Speed ×',self.clip_speed)]:
            ttk.Label(edit,text=title).pack(side='left',padx=(4,1));ttk.Entry(edit,textvariable=var,width=11).pack(side='left')
        ttk.Button(edit,text='Apply',command=self.apply_clip).pack(side='left',padx=4)
        ttk.Button(edit,text='Reset',command=self.reset_clip).pack(side='left')
        actions=ttk.Frame(media);actions.pack(fill='x',pady=(4,0))
        ttk.Button(actions,text='Preview frame',command=self.preview_clip).pack(side='left',padx=2)
        ttk.Button(actions,text='Open source',command=self.open_clip).pack(side='left',padx=2)
        ttk.Button(actions,text='Refresh durations',command=self.refresh_durations).pack(side='left',padx=2)
        more=ttk.Frame(media);more.pack(fill='x',pady=2)
        toolbar(more,[('Split clip',self.split_clip),('Bulk speed',self.bulk_speed),('Reverse order',self.reverse_clips),('Shuffle order',self.shuffle_clips),('Undo',self.undo),('Redo',self.redo),('Reset all edits',self.reset_all),('Export timeline',self.export_plan)])
        transforms=ttk.Frame(media);transforms.pack(fill='x',pady=2)
        self.clip_rotation=tk.StringVar(value='0');self.clip_mirror=tk.BooleanVar(value=False);self.clip_gray=tk.BooleanVar(value=False)
        ttk.Label(transforms,text='Rotate').pack(side='left');ttk.Combobox(transforms,textvariable=self.clip_rotation,values=('0','90','180','270'),state='readonly',width=5).pack(side='left',padx=4)
        ttk.Checkbutton(transforms,text='Mirror',variable=self.clip_mirror).pack(side='left');ttk.Checkbutton(transforms,text='Grayscale',variable=self.clip_gray).pack(side='left');ttk.Button(transforms,text='Apply transforms',command=self.apply_clip).pack(side='left',padx=4)
        self.clip_detail=tk.StringVar(value='Select a clip to edit its start, end and speed.');ttk.Label(media,textvariable=self.clip_detail,wraplength=500).pack(anchor='w')
        self.summary=tk.StringVar(value='Add clips to see the planned duration.')
        summary=ttk.LabelFrame(parent,text='3  Montage length and order',padding=5);summary.pack(fill='x')
        controls=ttk.Frame(summary);controls.pack(fill='x')
        ttk.Label(controls,text='Mode').pack(side='left')
        modes=ttk.Combobox(controls,textvariable=self.vars['montage_mode'],values=('fit','trim','legacy'),state='readonly',width=10);modes.pack(side='left',padx=4)
        ttk.Label(controls,text='Order').pack(side='left',padx=(8,0))
        ttk.Combobox(controls,textvariable=self.vars['selection_mode'],values=('sequential','random'),state='readonly',width=12).pack(side='left',padx=4)
        ttk.Label(summary,textvariable=self.summary,wraplength=500).pack(anchor='w',padx=5)
        for k in ('montage_mode','selection_mode','fps','max_clip_duration','allow_reuse'):
            self.vars[k].trace_add('write',lambda *_:self._update_rows())

    def _selected_job(self):
        ids=self.tree.selection()
        if len(ids)!=1:return None
        i=int(ids[0]);return self.jobs[i] if i<len(self.jobs) else None

    def _job_clips(self,job):
        if 'clips' not in job:
            folder=Path(job.get('media') or '__montagez_no_folder__')
            job['clips']=clips_for(job,sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in MEDIA),key=natural_key) if folder.is_dir() else [])
        return job['clips']

    def _job_required(self):
        if self.running:return None
        job=self._selected_job()
        if job is None:messagebox.showinfo('Choose narration','Add or select one audio file first.')
        return job

    def _clip_ids(self):return sorted(map(int,self.clip_tree.selection()))
    def _single_clip(self):
        job=self._selected_job();ids=self._clip_ids()
        if job is None or len(ids)!=1:return None
        clips=self._job_clips(job);return clips[ids[0]] if ids[0]<len(clips) else None

    def refresh(self,select=None):
        old=self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for i,j in enumerate(self.jobs):
            count=len(j['clips']) if 'clips' in j else 'folder'
            self.tree.insert('','end',iid=str(i),values=(Path(j['audio']).name,time_text(self._duration(j['audio'],'a')),count,j.get('state','Queued')))
            self._request_duration(j['audio'],'a')
        choices=[str(select)] if select is not None else [x for x in old if self.tree.exists(x)]
        if not choices and self.jobs:choices=['0']
        if choices:self.tree.selection_set(choices)
        self._show_job()

    def _show_job(self,force=False,select=None):
        job=self._selected_job()
        if not force and job is self._display_job:
            self._update_rows();return
        self._display_job=job;self.clip_tree.delete(*self.clip_tree.get_children())
        if job is not None:
            clips=self._job_clips(job)
            for i,c in enumerate(clips):self.clip_tree.insert('','end',iid=str(i),values=(Path(c['path']).name,'—','—','—','—','—'))
            if select is not None and 0<=select<len(clips):self.clip_tree.selection_set(str(select));self.clip_tree.see(str(select))
            elif clips:self.clip_tree.selection_set('0')
        self._select_clip();self._update_rows()

    def _changed(self,select=None):
        job=self._selected_job()
        if job is not None:job['state']='Queued'
        self._show_job(force=True,select=select);self.refresh()

    def add(self):
        if self.running:return
        names=filedialog.askopenfilenames(title='Select narration or TTS audio',filetypes=[('Audio files',' '.join('*'+x for x in AUDIO)),('All files','*')])
        if names:
            self.checkpoint()
            self.jobs.extend(dict(audio=str(Path(p).resolve()),media='',clips=[],state='Queued') for p in names);self.refresh(len(self.jobs)-len(names))

    def replace_audio(self):
        job=self._job_required()
        if job is None:return
        p=filedialog.askopenfilename(title='Replace narration',filetypes=[('Audio files',' '.join('*'+x for x in AUDIO)),('All files','*')])
        if p:self.checkpoint();job['audio']=str(Path(p).resolve());self._changed()

    def listen_audio(self):
        job=self._selected_job()
        if job:
            try:open_media(job['audio'])
            except OSError as e:messagebox.showerror('Audio playback',str(e))

    def add_clips(self):
        job=self._job_required()
        if job is None:return
        paths=filedialog.askopenfilenames(title='Choose individual video clips and images',filetypes=[('Video and images',' '.join('*'+x for x in MEDIA)),('All files','*')])
        if paths:
            self.checkpoint();items=self._job_clips(job);index=len(items);items.extend(new_clip(p) for p in sorted(paths,key=natural_key));self._changed(index)

    def add_clip_folder(self):
        job=self._job_required()
        if job is None:return
        path=filedialog.askdirectory(title='Add all media from folder')
        if not path:return
        try:paths=sorted((p for p in Path(path).iterdir() if p.is_file() and p.suffix.lower() in MEDIA),key=natural_key)
        except OSError as e:messagebox.showerror('Media folder',str(e));return
        if not paths:messagebox.showinfo('No media','No supported videos or images in that folder.');return
        self.checkpoint();items=self._job_clips(job);index=len(items);items.extend(new_clip(p) for p in paths);self._changed(index)

    def replace_clip(self):
        job=self._job_required();ids=self._clip_ids()
        if job is None or len(ids)!=1:return
        p=filedialog.askopenfilename(title='Replace selected clip',filetypes=[('Video and images',' '.join('*'+x for x in MEDIA)),('All files','*')])
        if p:self.checkpoint();self._job_clips(job)[ids[0]]=new_clip(p);self._changed(ids[0])

    def remove_clips(self):
        if self.running:return
        job=self._selected_job();ids=self._clip_ids()
        if job is None or not ids:return
        self.checkpoint();items=self._job_clips(job)
        for i in reversed(ids):del items[i]
        self._changed(min(ids[0],len(items)-1) if items else None)

    def move_clips(self,delta):
        if self.running:return
        job=self._selected_job()
        if job is None:return
        self.checkpoint();ids=move_rows(self._job_clips(job),self._clip_ids(),delta)
        if ids:
            self._changed(ids[0]);self.clip_tree.selection_set([str(i) for i in ids])

    def sort_clips(self):
        if self.running:return
        job=self._selected_job()
        if job is not None:self.checkpoint();self._job_clips(job).sort(key=lambda c:natural_key(c['path']));self._changed(0)

    def _drag_start(self,event):
        row=self.clip_tree.identify_row(event.y);self._drag=(int(row),event.y) if row else None

    def _drag_end(self,event):
        start=self._drag;self._drag=None
        if self.running or start is None or abs(event.y-start[1])<6:return
        row=self.clip_tree.identify_row(event.y);job=self._selected_job()
        if not row or job is None:return
        items=self._job_clips(job);i,j=start[0],int(row)
        if i!=j:self.checkpoint();items.insert(j,items.pop(i));self._changed(j)

    def _select_clip(self):
        c=self._single_clip()
        if not c:
            self.clip_start.set('0');self.clip_end.set('');self.clip_speed.set('1');self.clip_rotation.set('0');self.clip_mirror.set(False);self.clip_gray.set(False);self.clip_detail.set('Select one clip to edit it.');return
        self.clip_start.set(str(c.get('start',0)));self.clip_end.set('' if c.get('end') is None else str(c['end']));self.clip_speed.set(str(c.get('speed',1)))
        self.clip_rotation.set(str(c.get('rotation',0)));self.clip_mirror.set(c.get('mirror',False));self.clip_gray.set(c.get('gray',False));self.clip_detail.set(str(c['path']))

    def apply_clip(self):
        if self.running:return
        job=self._selected_job();c=self._single_clip();ids=self._clip_ids()
        if job is None or c is None:return
        try:
            edited=validate_clip(dict(path=c['path'],start=parse_time(self.clip_start.get()),end=parse_time(self.clip_end.get()) if self.clip_end.get().strip() else None,speed=float(self.clip_speed.get()),rotation=int(self.clip_rotation.get()),mirror=self.clip_mirror.get(),gray=self.clip_gray.get()))
            length=self._duration(c['path'],'v')
            if length is not None and (edited['start']>=length or (edited['end'] is not None and edited['end']>length+.001)):raise ValueError('Trim must be within the source duration.')
            self.checkpoint();self._job_clips(job)[ids[0]]=edited;self._changed(ids[0])
        except Exception as e:messagebox.showerror('Clip settings',str(e))

    def reset_clip(self):
        if self.running:return
        job=self._selected_job();c=self._single_clip();ids=self._clip_ids()
        if job is not None and c is not None:self.checkpoint();self._job_clips(job)[ids[0]]=new_clip(c['path']);self._changed(ids[0])

    def open_clip(self):
        c=self._single_clip()
        if c:
            try:open_media(c['path'])
            except OSError as e:messagebox.showerror('Media playback',str(e))

    def _tool(self,name):
        private=self._meta_data/'ffmpeg'/(name+('.exe' if os.name=='nt' else ''))
        return str(private) if private.is_file() else shutil.which(name)

    def _duration(self,path,kind):
        return self._durations.get((str(path),kind))

    def _request_duration(self,path,kind):
        key=(str(path),kind)
        if key in self._durations or key in self._pending:return
        if not self._tool('ffprobe'):return
        self._pending.add(key);self._meta_tasks.put(('duration',key,self._tool('ffprobe')))

    def refresh_durations(self):
        self._durations.clear();self._update_rows()
        for j in self.jobs:self._request_duration(j['audio'],'a')

    def _meta_worker(self):
        while True:
            task,key,tool=self._meta_tasks.get()
            try:
                if task=='duration':
                    path,kind=key
                    p=subprocess.run([tool,'-v','error','-select_streams',kind+':0','-show_entries','stream=duration:format=duration','-of','json',path],capture_output=True,timeout=20,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    d=json.loads(p.stdout);streams=d.get('streams',[])
                    if not streams:raise ValueError('Missing stream')
                    value=streams[0].get('duration')
                    if value in (None,'N/A'):value=d['format']['duration']
                    value=float(value)
                    if not value>0:raise ValueError('Invalid duration')
                    self.events.put(('media_meta',(key,value)))
                else:
                    token,path,start=key
                    p=subprocess.run([tool,'-v','error','-ss',str(start),'-i',path,'-map','0:v:0','-frames:v','1','-vf','scale=480:270:force_original_aspect_ratio=decrease','-threads','1','-c:v','png','-f','image2pipe','-'],capture_output=True,timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    if p.returncode or not p.stdout:raise ValueError('Cannot decode preview frame')
                    self.events.put(('media_preview',(token,base64.b64encode(p.stdout).decode('ascii'))))
            except Exception:
                self.events.put(('media_meta',(key,None)) if task=='duration' else ('media_preview',(key[0],None)))

    def preview_clip(self):
        c=self._single_clip();tool=self._tool('ffmpeg')
        if c is None:return
        if not tool:messagebox.showinfo('Preview','Install FFmpeg in Engine & setup first.');return
        self._preview_id+=1
        self._meta_tasks.put(('preview',(self._preview_id,c['path'],c.get('start',0)),tool))
        self.clip_detail.set('Loading preview…')

    def media_event(self,kind,data):
        if kind=='media_meta':
            key,value=data;self._pending.discard(key);self._durations[key]=value;self._update_rows()
            for i,j in enumerate(self.jobs):
                if str(j['audio'])==key[0] and key[1]=='a' and self.tree.exists(str(i)):self.tree.set(str(i),'duration',time_text(value))
        elif kind=='media_preview':
            token,png=data
            if token!=self._preview_id:return
            if not png:messagebox.showerror('Preview','Cannot decode a frame from the selected file.');return
            try:
                win=tk.Toplevel(self);win.title('Clip preview');pic=tk.PhotoImage(data=png,format='png');label=ttk.Label(win,image=pic);label.image=pic;label.pack(padx=8,pady=8)
                ttk.Button(win,text='Close',command=win.destroy).pack(pady=6)
            except tk.TclError as e:messagebox.showerror('Preview',str(e))

    def _update_rows(self):
        if not hasattr(self,'clip_tree'):return
        job=self._selected_job()
        if job is None:
            self.audio_detail.set('Add or select one audio job to edit its video sequence.');self.summary.set('No audio selected');return
        items=self._job_clips(job);audio=self._duration(job['audio'],'a')
        self._request_duration(job['audio'],'a')
        self.audio_detail.set(f'{job["audio"]}   |   {time_text(audio)}')
        lengths=[];nominal=0;ready=True;planned={}
        try:image_seconds=float(self.vars['max_clip_duration'].get())
        except ValueError:image_seconds=5
        for c in items:
            image=Path(c['path']).suffix.lower() in IMAGES
            duration=image_seconds if image else self._duration(c['path'],'v')
            if not image:self._request_duration(c['path'],'v')
            lengths.append(duration)
            if duration is None:ready=False;continue
            nominal+=max(0,min(c.get('end') or duration,duration)-c.get('start',0))/max(.05,float(c.get('speed',1)))
        mode=self.vars['montage_mode'].get();order=self.vars['selection_mode'].get();note=''
        if ready and audio and items and mode in ('fit','trim'):
            try:
                if order=='random' and mode=='trim':
                    note='Random order changes which clips are cut.'
                else:
                    fps=int(self.vars['fps'].get());plan=make_plan(items,audio,fps,lambda p,k:self._duration(p,k) or next(lengths[i] for i,c in enumerate(items) if str(Path(c['path']).resolve())==p),mode,image_seconds,self.vars['allow_reuse'].get())
                    for c in plan:
                        key=str(Path(c['path']).resolve());planned[key]=planned.get(key,0)+c['frames']/fps
                    if mode=='fit' and nominal>0:note=f'Automatic speed factor {nominal/audio:.2f}×'
                    elif mode=='trim':note=f'{len(plan)} output clips'
            except Exception as e:note=str(e)
        elif mode=='legacy':note='Original mov3 planning; manual trim/speed not applied.'
        from collections import Counter
        counts=Counter(str(Path(c['path']).resolve()) for c in items)
        for i,c in enumerate(items):
            if self.clip_tree.exists(str(i)):
                key=str(Path(c['path']).resolve())
                # For a duplicated path, a single planned total would be misleading.
                duplicate=counts[key]>1
                self.clip_tree.item(str(i),values=(Path(c['path']).name,time_text(lengths[i]),time_text(c.get('start',0)),time_text(c.get('end')) if c.get('end') is not None else 'Full',f'{float(c.get("speed",1)):.2f}×',time_text(planned.get(key)) if not duplicate else 'Repeated'))
        self.summary.set(f'{len(items)} clips | Selected: {time_text(nominal) if ready else "reading…"} | Audio: {time_text(audio)}'+(' | '+note if note else ''))
