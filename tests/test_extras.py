import unittest,tempfile,shutil,subprocess
from pathlib import Path
from studio import options,DEFAULT
from timeline import validate_clip
from worker import render,probe

class ExtrasTests(unittest.TestCase):
    def test_options(self):
        v=options(dict(DEFAULT,framing='cover',threads='4',volume='80',audio_bitrate='128'))
        self.assertEqual(v['threads'],4);self.assertEqual(v['volume'],80)
        with self.assertRaises(ValueError):options(dict(DEFAULT,threads='0'))
    def test_transform_validation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.mp4';p.touch()
            c=validate_clip(dict(path=str(p),rotation=90,mirror=True,gray=True))
            self.assertEqual(c['rotation'],90);self.assertTrue(c['mirror']);self.assertTrue(c['gray'])
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_render_extras(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);v=root/'v.mp4';a=root/'a.wav'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=red:s=120x160:r=25:d=2','-c:v','libx264','-pix_fmt','yuv420p',str(v)],check=True)
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=duration=2','-c:a','pcm_s16le',str(a)],check=True)
            settings=options(dict(DEFAULT,resolution='160x120',fps='25',preset='ultrafast',framing='cover',volume='75',audio_fade_in='.1',audio_fade_out='.1',audio_bitrate='128'))
            p=render(dict(audio=str(a),media=str(root),clips=[dict(path=str(v),rotation=90,mirror=True,gray=True)],output=str(root/'out'),settings=settings))
            self.assertAlmostEqual(probe(p,'a'),2,delta=.15);self.assertAlmostEqual(probe(p,'v'),2,delta=.2)
