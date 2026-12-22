"""Verify original Library sources and prepare the isolated upstream projects."""
import argparse,hashlib,json,os,pathlib,subprocess,sys,zipfile
p=argparse.ArgumentParser();p.add_argument('archives');p.add_argument('destination');a=p.parse_args()
root=pathlib.Path(a.archives);dst=pathlib.Path(a.destination).resolve();dst.mkdir(parents=True,exist_ok=True)
manifest=json.loads(pathlib.Path(__file__).with_name('source-manifest.json').read_text())
for name,meta in manifest.items():
    path=root/name
    if not path.is_file():raise FileNotFoundError(path)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=meta['sha256']:raise ValueError('Archive hash differs: '+name)
    if name.endswith('.zip'):
        with zipfile.ZipFile(path) as z:
            for member in z.infolist():
                if not (dst/member.filename).resolve().is_relative_to(dst):raise ValueError('Unsafe archive member')
            z.extractall(dst)
brileta=next(dst.glob('brileta-*'))
env=os.environ.copy();env.setdefault('CC','gcc')
subprocess.run([sys.executable,'setup.py','build_ext','--inplace'],cwd=brileta,env=env,check=True)
print('Verified project sources ready:',dst)
