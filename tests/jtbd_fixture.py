from pathlib import Path
import json


def reviewed():
    return dict(situation='Before sending a proposal', job='Recover a missing paragraph',
                alternative='Overwrite a single file', limitation='The old text is gone',
                alternative_source='Overwrite exercise, step 2', checked_on='2024-01-15',
                advantage='Restore one paragraph from an earlier revision',
                outcome='Keep the current prices and the old terms',
                why_now='The proposal is due today', interchangeable=False,
                swap_reason='The overwritten file has no revision history')


def complete(path):
    path = Path(path)
    data = json.loads(path.read_text())
    data.update(jtbd=reviewed(), support='History panel at 00:04', verified=True)
    path.write_text(json.dumps(data))
