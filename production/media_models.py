"""The agent owns executable paths. A product profile cannot configure a process."""
import os
from pathlib import Path

from trends.storage import read

AGENT = Path(__file__).resolve().parents[1]
LOCAL = AGENT/'.local'


def config(folder):
    settings = {}
    if folder.parent == AGENT/'products':
        path = LOCAL/'renderers'/folder.name/'media.json'
        if path.resolve()==path:
            settings = read(path,{})
    def path(key,env,default=''):
        name = os.environ.get(env) or settings.get(key) or default
        if name and Path(name).is_absolute() and Path(name).is_file():
            return Path(name)
    cli = path('parakeet','SMM_PARAKEET_CLI')
    models = os.environ.get('SMM_PARAKEET_MODELS') or settings.get('parakeet_models')
    parakeet = None
    if cli and models and Path(models).is_absolute() and (Path(models)/'parakeet_vocab.json').is_file():
        parakeet = (str(cli),models)
    runtime = path('python','SMM_VLM_PYTHON',LOCAL/'vision-env/bin/python')
    model = path('vision','SMM_VLM_MODEL')
    return parakeet, ((runtime,model) if runtime and model else None)
