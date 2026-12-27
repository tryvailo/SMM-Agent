"""Re-examine the original pixels at selected opening timestamps, offline."""
from trends.hook_objects import mentions
from . import vision_detail


def positions(scenes):
    # H locations alone do not identify an object worth a second VLM pass.
    return sorted({r['start'] for r in scenes if 0 <= r['start'] < 3
                   and mentions(r.get('wide_text') or r['text'])})[:6]


def describe(path, times, runtime, work):
    # A new worker conversation sees neither the initial guess nor a leading question.
    folder = work/'object-review'
    folder.mkdir(mode=0o700)
    return vision_detail.describe(path, times, runtime, folder)
