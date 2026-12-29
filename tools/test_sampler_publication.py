"""Exercise the PlatformIO post-build hook without writing real firmware files."""
import json
from pathlib import Path
import runpy
import tempfile
from unittest.mock import Mock

root = Path(__file__).resolve().parents[1]
env = Mock()
hook = runpy.run_path(str(root / 'generate_user_custom.py'),
                     init_globals={'Import': lambda _: None, 'env': env})
export = env.AddPostAction.call_args.args[1]
catalog = json.loads((root / 'docs/firmware/catalog.json').read_text())
others = [entry for entry in catalog['firmware'] if entry['app'] != 'sampler']
beta = {'id': 'kantan-sampler-current', 'app': 'sampler'}
bridge = {'id': 'sampler-migration', 'app': 'sampler', 'version': '0.9.8'}
with tempfile.TemporaryDirectory() as temp:
    path = Path(temp) / 'docs/firmware/catalog.json'
    path.parent.mkdir(parents=True)
    env.subst.side_effect = {'$PROJECT_DIR': temp, '$PIOENV': 'sampler_s3'}.__getitem__
    env.BoardConfig.return_value = {'build.mcu': 'esp32s3'}
    for items in ([], [bridge], [bridge, beta], [{'app': 'sampler', 'id': 'unknown'}]):
        original = json.dumps({'firmware': items + others})
        path.write_text(original)
        export(None, [], env)
        assert path.read_text() == original and list(path.parent.iterdir()) == [path]
        env.Execute.assert_not_called()
    path.write_text(json.dumps({'firmware': [beta] + others}))
    assert hook['sampler_beta_output_enabled'](temp)
print('PASS: Sampler migration and Sequencer entries protected from beta exports')
