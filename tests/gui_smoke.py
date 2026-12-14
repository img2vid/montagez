import sys,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from studio import App
with tempfile.TemporaryDirectory() as d:
    root=Path(d); audio=root/'voice.wav';a=root/'2.mp4';b=root/'10.mp4'
    for p in (audio,a,b):p.touch()
    app=App();app.geometry('640x480');app.update();assert app.winfo_width()<=640;app.withdraw();app.update()
    try:
        with patch('media_editor.filedialog.askopenfilenames',return_value=(str(audio),)):app.add()
        app.update();assert len(app.jobs)==1 and app.jobs[0]['clips']==[]
        with patch('media_editor.filedialog.askopenfilenames',return_value=(str(b),str(a))):app.add_clips()
        app.update();assert [Path(c['path']).name for c in app.jobs[0]['clips']]==['2.mp4','10.mp4']
        app.clip_tree.selection_set('1');app.update();app.move_clips(-1);app.update()
        assert [Path(c['path']).name for c in app.jobs[0]['clips']]==['10.mp4','2.mp4']
        app.clip_tree.selection_set('0');app.update()
        app.clip_start.set('0:01');app.clip_end.set('4');app.clip_speed.set('1.5');app.apply_clip();app.update()
        assert app.jobs[0]['clips'][0]['start']==1 and app.jobs[0]['clips'][0]['end']==4 and app.jobs[0]['clips'][0]['speed']==1.5
        app.clip_tree.selection_set('0');app.update();app.duplicate_clips();app.update();assert len(app.jobs[0]['clips'])==3
        app.undo();app.update();assert len(app.jobs[0]['clips'])==2
        app.redo();app.update();assert len(app.jobs[0]['clips'])==3
        app.undo();app.update();app.theme_choice.set('Dark');app.change_theme();app.preset('Low-end PC • 720p');assert app.vars['resolution'].get()=='1280x720'
        app.clip_tree.selection_set('0');app.update();app.remove_clips();app.update()
        assert len(app.jobs[0]['clips'])==1
    finally:app.destroy()
print('Integrated media workspace smoke test passed')
