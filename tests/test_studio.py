import tempfile, unittest, shutil, subprocess
from pathlib import Path
from studio import DEFAULT,options,media_files,install_engine,PIN
from worker import mux,probe,unique_output

class Tests(unittest.TestCase):
    def test_ffmpeg_unpack(self):
        import zipfile
        from ffmpeg_setup import NAMES,unpack
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);archive=root/'ff.zip'
            with zipfile.ZipFile(archive,'w') as z:
                for name in NAMES:z.writestr('build/bin/'+name,b'example')
                z.writestr('../../outside',b'ignored')
            unpack(archive,root/'bin')
            for name in NAMES:self.assertEqual((root/'bin'/name).read_bytes(),b'example')
            self.assertFalse((root/'outside').exists())
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_real_x264(self):
        from ffmpeg_setup import usable
        self.assertTrue(usable(Path(shutil.which('ffmpeg')).parent))
    def test_fit_plan(self):
        from timeline import make_plan,natural_key
        self.assertEqual(sorted(['10.mp4','2.mp4','1.mp4'],key=natural_key),['1.mp4','2.mp4','10.mp4'])
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a.mp4';b=Path(d)/'b.mp4';a.touch();b.touch()
            clips=[dict(path=str(a),start=1,end=5),dict(path=str(b))]
            plan=make_plan(clips,12,25,lambda p,k:8 if p.endswith('a.mp4') else 2)
            self.assertEqual([p['frames'] for p in plan],[200,100])
            self.assertAlmostEqual(plan[0]['actual_speed'],.5)
            plan=make_plan(clips,3,25,lambda p,k:8,'trim')
            self.assertEqual(len(plan),1);self.assertEqual(plan[0]['frames'],75)
            self.assertAlmostEqual(plan[0]['source'],3)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_ordered_mp4(self):
        from worker import render
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a=root/'red.mp4';b=root/'blue.mp4';audio=root/'narration.wav';out=root/'out'
            for path,color in [(a,'red'),(b,'blue')]:
                subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'color=c={color}:s=160x120:r=25:d=2','-c:v','libx264','-pix_fmt','yuv420p',str(path)],check=True)
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=duration=6','-c:a','pcm_s16le',str(audio)],check=True)
            cfg=options(dict(DEFAULT,resolution='160x120',fps='25',preset='ultrafast',montage_mode='fit'))
            p=render(dict(audio=str(audio),media=str(root),clips=[dict(path=str(b)),dict(path=str(a))],output=str(out),settings=cfg))
            self.assertAlmostEqual(probe(p,'a'),6,delta=.15);self.assertAlmostEqual(probe(p,'v'),6,delta=.2)
            def pixel(t):
                return subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',str(p),'-frames:v','1','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','-'])
            early=pixel(1);late=pixel(4)
            self.assertGreater(early[2],early[0]);self.assertGreater(late[0],late[2])
    def test_engine_zip(self):
        import io, zipfile
        from unittest.mock import patch
        def archive(bad=False):
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w') as z:
                for name in ['src/core/engine.py','config/settings.toml']:
                    z.writestr('mov3-'+PIN+'/'+name,'test')
                if bad:z.writestr('mov3-'+PIN+'/../escape','bad')
            return buf.getvalue()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch('urllib.request.urlopen',return_value=io.BytesIO(archive())):
                install_engine(root/'engine')
                self.assertTrue((root/'engine/src/core/engine.py').is_file())
            with patch('urllib.request.urlopen',return_value=io.BytesIO(archive(True))):
                with self.assertRaises(ValueError):install_engine(root/'bad')
                self.assertFalse((root/'bad').exists())
                self.assertFalse((root/'escape').exists())
            with patch('urllib.request.urlopen',return_value=io.BytesIO(archive())):
                with self.assertRaises(RuntimeError):install_engine(root/'cancelled',lambda:True)
                self.assertFalse((root/'cancelled').exists())
    def test_options(self):
        self.assertEqual(options(DEFAULT)['resolution'],[1920,1080]); self.assertEqual(options(DEFAULT)['fps'],30)
    def test_invalid(self):
        for change in [dict(resolution='1x1'),dict(min_clip_duration='9'),dict(effect_probability='nan'),dict(crf='52'),dict(overlap_duration='3')]:
            with self.assertRaises(ValueError):options(dict(DEFAULT,**change))
    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for name in ['b.JPG','a.mp4','not.txt']:(p/name).touch()
            self.assertEqual([x.name for x in media_files(p)],['a.mp4','b.JPG'])
            (p/'book_final.mp4').touch();self.assertEqual(unique_output(p,'book').name,'book_final_2.mp4')
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_mux(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);v=p/'visual.mp4';a=p/'audio.wav';o=p/'out.mp4'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=s=160x120:r=25:d=1','-c:v','libx264','-pix_fmt','yuv420p',str(v)],check=True)
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=2','-c:a','pcm_s16le',str(a)],check=True)
            mux(v,a,o,2,25,'ultrafast',23);self.assertAlmostEqual(probe(o,'a'),2,delta=.15);self.assertAlmostEqual(probe(o,'v'),2,delta=.2)
if __name__=='__main__':unittest.main()
