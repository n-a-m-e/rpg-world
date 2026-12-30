"""Reconstruct isolated environments from a verified portable bundle."""
import pathlib
import subprocess
import sys
import venv

def install(bundle, destination):
    bundle=pathlib.Path(bundle).resolve()
    destination=pathlib.Path(destination).resolve()
    destination.mkdir(parents=True,exist_ok=False)
    for lock in sorted((bundle/'engine-dependencies').glob('*/resolved.txt')):
        target=destination/lock.parent.name
        venv.EnvBuilder(with_pip=True).create(target)
        python=str(target/'bin/python')
        subprocess.run([python,'-m','pip','install','--no-index','--find-links',str(bundle/'wheelhouse'),'-r',str(lock)],check=True)
        subprocess.run([python,'-m','pip','check'],check=True)
    print(f'RPG_WORLD_ENGINE_ENVS={destination}')

if __name__=='__main__':
    install(*sys.argv[1:])
