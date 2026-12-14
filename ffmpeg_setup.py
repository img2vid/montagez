"""Per-user FFmpeg setup. Downloads from the upstream binary provider, not Montagez."""
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

API = 'https://api.github.com/repos/FFmpeg-Builds/FFmpeg-Builds/releases/tags/latest'
SUFFIX = '.exe' if os.name == 'nt' else ''
NAMES = ('ffmpeg'+SUFFIX, 'ffprobe'+SUFFIX)

def call(cmd):
    return subprocess.run([str(x) for x in cmd], capture_output=True, text=True, errors='replace', timeout=30, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))

def usable(folder):
    try:
        folder=Path(folder)
        ff,probe=(folder/n for n in NAMES)
        if not ff.is_file() or not probe.is_file():return False
        # Verify a real CPU encode, not just the presence of the encoder name.
        result=call([ff,'-hide_banner','-loglevel','error','-f','lavfi','-i','color=s=64x64:r=5','-frames:v','1','-c:v','libx264','-pix_fmt','yuv420p','-f','null','-'])
        return result.returncode==0 and call([probe,'-version']).returncode==0
    except (OSError,subprocess.SubprocessError):return False

def activate(folder):
    folder=str(Path(folder).resolve())
    os.environ['PATH']=folder+os.pathsep+os.environ.get('PATH','')
    return Path(folder)

def find(data):
    private=Path(data)/'ffmpeg'
    if usable(private):return activate(private)
    ff=shutil.which('ffmpeg')
    if ff and usable(Path(ff).parent):return activate(Path(ff).parent)
    # If an incompatible FFmpeg precedes a good one, inspect the rest of PATH.
    for entry in os.environ.get('PATH','').split(os.pathsep):
        if entry and usable(entry):return activate(entry)
    return None

def asset_name():
    machine=platform.machine().lower()
    if machine not in ('x86_64','amd64'):raise RuntimeError('Automatic FFmpeg download supports 64-bit Intel/AMD only. Install FFmpeg with libx264 for this architecture.')
    if os.name=='nt':return 'ffmpeg-n8.1-latest-win64-gpl-8.1.zip'
    if platform.system()=='Linux':return 'ffmpeg-n8.1-latest-linux64-gpl-8.1.tar.xz'
    raise RuntimeError('Install FFmpeg with libx264 for this operating system.')

def request(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Montagez','Accept':'application/vnd.github+json' if url==API else 'application/octet-stream'}),timeout=45)

def download_asset(name,destination,cancelled,log):
    with request(API) as response:
        metadata=json.load(response)
    item=next((x for x in metadata.get('assets',[]) if x['name']==name),None)
    if not item:raise RuntimeError('FFmpeg download is temporarily unavailable from its provider.')
    digest=item.get('digest') or ''
    if not re.fullmatch(r'sha256:[0-9a-fA-F]{64}',digest):raise RuntimeError('The FFmpeg provider did not supply a SHA256 checksum.')
    expected=int(item['size'])
    if not 0<expected<=400*1024*1024:raise RuntimeError('Unexpected FFmpeg archive size.')
    url=item['browser_download_url']
    if not url.startswith('https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/'):raise RuntimeError('Unexpected FFmpeg download location.')
    h=hashlib.sha256();total=0;last=-1
    with request(url) as response,Path(destination).open('wb') as out:
        while True:
            if cancelled():raise RuntimeError('FFmpeg setup cancelled.')
            block=response.read(1024*1024)
            if not block:break
            total+=len(block)
            if total>expected:raise RuntimeError('FFmpeg archive larger than expected.')
            h.update(block);out.write(block)
            pct=total*100//expected
            if pct//10>last:last=pct//10;log(f'Downloading FFmpeg: {pct}%')
    if total!=expected or h.hexdigest().lower()!=digest[7:].lower():raise RuntimeError('FFmpeg download checksum mismatch. Please retry setup.')
    log('FFmpeg download checksum verified.')

def unpack(archive, target, cancelled=lambda:False):
    """Extract only the two expected regular binaries, never archive paths."""
    target=Path(target);target.mkdir()
    found=set()
    def copy(name,size,source):
        if cancelled():raise RuntimeError('FFmpeg setup cancelled.')
        if name in found or not 0<size<=500*1024*1024:raise ValueError('Invalid FFmpeg archive entry.')
        dest=target/name
        with source,dest.open('wb') as out:
            while True:
                if cancelled():raise RuntimeError('FFmpeg setup cancelled.')
                chunk=source.read(1024*1024)
                if not chunk:break
                out.write(chunk)
        dest.chmod(0o755);found.add(name)
    if str(archive).endswith('.zip'):
        with zipfile.ZipFile(archive) as z:
            for i in z.infolist():
                parts=i.filename.split('/')
                if len(parts)==3 and parts[1]=='bin' and parts[2] in NAMES and not i.is_dir():
                    import stat
                    if stat.S_ISLNK(i.external_attr>>16):raise ValueError('Unexpected symlink.')
                    copy(parts[2],i.file_size,z.open(i))
    else:
        with tarfile.open(archive,'r:xz') as t:
            for i in t:
                parts=i.name.removeprefix('./').split('/')
                if len(parts) in (2,3) and parts[-1] in NAMES and (len(parts)==2 or parts[1]=='bin'):
                    if not i.isfile():raise ValueError('Unexpected non-regular file.')
                    copy(parts[-1],i.size,t.extractfile(i))
    if found!=set(NAMES):raise ValueError('FFmpeg or ffprobe is missing from the archive.')

def install(data,cancelled=lambda:False,log=print,force=False):
    data=Path(data);data.mkdir(parents=True,exist_ok=True)
    if not force:
        existing=find(data)
        if existing:log('FFmpeg and libx264 are ready.');return existing
    if cancelled():raise RuntimeError('FFmpeg setup cancelled.')
    name=asset_name(); target=data/'ffmpeg'
    log('Downloading FFmpeg and ffprobe with H.264 CPU support…')
    with tempfile.TemporaryDirectory(prefix='.ffmpeg-',dir=data) as d:
        temp=Path(d);archive=temp/name;staged=temp/'bin'
        download_asset(name,archive,cancelled,log)
        unpack(archive,staged,cancelled)
        if not usable(staged):raise RuntimeError('The downloaded FFmpeg could not encode with libx264 on this computer.')
        if cancelled():raise RuntimeError('FFmpeg setup cancelled.')
        backup=temp/'previous'
        if target.exists():target.rename(backup)
        try:staged.rename(target)
        except OSError:
            if backup.exists():backup.rename(target)
            raise
    log('FFmpeg, ffprobe and libx264 installed successfully.')
    return activate(target)
