"""Additional editing, project and export controls."""
import copy
import csv
import json
import random
from pathlib import Path
from tkinter import ttk, filedialog, messagebox, simpledialog
from timeline import IMAGES, make_plan
from media_editor import time_text, parse_time

PRESETS={
    'YouTube • Full HD':dict(resolution='1920x1080',fps='30',crf='21',preset='fast',codec='libx264'),
    'Low-end PC • 720p':dict(resolution='1280x720',fps='25',crf='25',preset='veryfast',codec='libx264',threads='2'),
    'Quick preview • 480p':dict(resolution='854x480',fps='24',crf='30',preset='ultrafast',codec='libx264'),
    'Shorts • Vertical':dict(resolution='1080x1920',fps='30',crf='23',preset='fast',codec='libx264'),
    'Square • Social':dict(resolution='1080x1080',fps='30',crf='23',preset='fast',codec='libx264'),
    'YouTube • 4K':dict(resolution='3840x2160',fps='30',crf='21',preset='fast',codec='libx264')
}
EXTRA=dict(framing='contain',background='black',threads='2',audio_bitrate='192',volume='100',audio_fade_in='0',audio_fade_out='0',normalize=False)

class ExtraMixin:
    def checkpoint(self):
        if self.running:return
        self._undo.append(copy.deepcopy(self.jobs));self._undo=self._undo[-30:];self._redo.clear()
    def undo(self):
        if self.running or not self._undo:return
        self._redo.append(copy.deepcopy(self.jobs));self.jobs=self._undo.pop();self.refresh()
    def redo(self):
        if self.running or not self._redo:return
        self._undo.append(copy.deepcopy(self.jobs));self.jobs=self._redo.pop();self.refresh()
    def preset(self,name):
        if self.running:return
        for k,v in PRESETS[name].items():self.vars[k].set(v)
        self.status.set('Preset applied: '+name)
    def duplicate_clips(self):
        job=self._selected_job();ids=self._clip_ids()
        if self.running or job is None or not ids:return
        self.checkpoint();items=self._job_clips(job);copies=[copy.deepcopy(items[i]) for i in ids];index=ids[-1]+1;items[index:index]=copies;self._changed(index)
    def reverse_clips(self):
        job=self._selected_job()
        if self.running or job is None:return
        self.checkpoint();self._job_clips(job).reverse();self._changed(0)
    def shuffle_clips(self):
        job=self._selected_job()
        if self.running or job is None:return
        self.checkpoint();random.shuffle(self._job_clips(job));self._changed(0)
    def reset_all(self):
        job=self._selected_job()
        if self.running or job is None:return
        if not messagebox.askyesno('Reset edits','Reset trim, speed, rotation and mirror for every clip in this job?'):return
        self.checkpoint()
        from media_editor import new_clip
        job['clips']=[new_clip(c['path']) for c in self._job_clips(job)];self._changed(0)
    def bulk_speed(self):
        job=self._selected_job();ids=self._clip_ids()
        if self.running or job is None or not ids:return
        value=simpledialog.askfloat('Speed','Playback speed for selected clips (0.05–20×)',initialvalue=1,minvalue=.05,maxvalue=20,parent=self)
        if value is None:return
        self.checkpoint()
        for i in ids:self._job_clips(job)[i]['speed']=value
        self._changed(ids[0])
    def split_clip(self):
        job=self._selected_job();c=self._single_clip();ids=self._clip_ids()
        if self.running or c is None or job is None or Path(c['path']).suffix.lower() in IMAGES:return
        length=c.get('end') or self._duration(c['path'],'v')
        if not length:messagebox.showinfo('Split','Wait for the source duration to be read.');return
        point=simpledialog.askstring('Split video','Split at source time (seconds or HH:MM:SS)',initialvalue=str((c.get('start',0)+length)/2),parent=self)
        if point is None:return
        try:
            point=parse_time(point)
            if not c.get('start',0)<point<length:raise ValueError('Split point must be inside the selected range.')
            self.checkpoint();a=dict(c,end=point);b=dict(c,start=point);self._job_clips(job)[ids[0]:ids[0]+1]=[a,b];self._changed(ids[0])
        except ValueError as e:messagebox.showerror('Split',str(e))
    def copy_sequence(self):
        job=self._selected_job()
        if self.running or job is None:return
        if not messagebox.askyesno('Copy sequence','Replace the video sequence of every other audio job with this sequence?'):return
        self.checkpoint()
        for j in self.jobs:
            if j is not job:j['clips']=copy.deepcopy(self._job_clips(job));j['state']='Queued'
        self.refresh()
    def export_plan(self):
        job=self._selected_job()
        if job is None:return
        try:
            mode=self.vars['montage_mode'].get()
            if mode=='legacy' or self.vars['selection_mode'].get()=='random':raise ValueError('Choose fit or trim and sequential order for an exact plan.')
            duration=self._duration(job['audio'],'a');fps=int(self.vars['fps'].get())
            if not duration:raise ValueError('Narration duration has not been read.')
            plan=make_plan(self._job_clips(job),duration,fps,lambda p,k:self._duration(p,k) or 0,mode,float(self.vars['max_clip_duration'].get()),self.vars['allow_reuse'].get())
            path=filedialog.asksaveasfilename(defaultextension='.csv',filetypes=[('Timeline CSV','*.csv')])
            if not path:return
            elapsed=0
            with open(path,'w',newline='',encoding='utf-8-sig') as out:
                w=csv.writer(out);w.writerow(['Clip','Timeline start','Timeline end','Source start seconds','Source duration seconds','Speed'])
                for c in plan:
                    length=c['frames']/fps;w.writerow([c['path'],time_text(elapsed),time_text(elapsed+length),c['start'],c['source'],c['actual_speed']]);elapsed+=length
            self.status.set('Timeline CSV saved')
        except Exception as e:messagebox.showerror('Export timeline',str(e))
    def select_all_clips(self):self.clip_tree.selection_set(self.clip_tree.get_children())
    def duplicate_job(self):
        job=self._selected_job()
        if self.running or job is None:return
        self.checkpoint();new=copy.deepcopy(job);new['state']='Queued';self.jobs.append(new);self.refresh(len(self.jobs)-1)
    def clear_log(self):
        self.log.configure(state='normal');self.log.delete('1.0','end');self.log.configure(state='disabled')
    def save_log(self):
        p=filedialog.asksaveasfilename(defaultextension='.txt',filetypes=[('Text log','*.txt')])
        if p:
            try:Path(p).write_text(self.log.get('1.0','end'),encoding='utf-8')
            except OSError as e:messagebox.showerror('Save log',str(e))
    def check_project(self):
        problems=[]
        for j in self.jobs:
            if not Path(j['audio']).is_file():problems.append('Missing audio: '+j['audio'])
            items=self._job_clips(j)
            if not items:problems.append('No video for '+Path(j['audio']).name)
            for c in items:
                if not Path(c['path']).is_file():problems.append('Missing video: '+c['path'])
        messagebox.showinfo('Project check','\n'.join(problems[:30]) if problems else f'{len(self.jobs)} audio jobs checked; no missing files found.')
