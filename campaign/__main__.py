"""Offline campaign commands. Keep revisions under the selected product."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

from trends.__main__ import offline, save
from trends.collect import read
from .brief import DIRECTIONS, GOALS, normalize, template
from .report import render
from .idea_score import score
from .router import METHOD_VERSION, route


def digest(obj):
    encoded = json.dumps(obj, sort_keys=True, allow_nan=False, ensure_ascii=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def private_dir(path):
    if path.resolve() != path or path.is_symlink():
        raise ValueError('Unexpected campaign link')
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def run(folder, action, name, source=None, slot=None, channel=None):
    if not re.fullmatch('[a-z0-9][a-z0-9-]{0,62}', name):
        raise ValueError('Use a campaign slug')
    if action != 'plan' and source is not None:
        raise ValueError('Only plan accepts an input file')
    if action == 'scripts':
        if not isinstance(slot,list) or not slot or len(set(slot)) != len(slot):
            raise ValueError('Select one or more distinct slots with --slot')
    elif action == 'handoff':
        if slot is None or channel is None:
            raise ValueError('Select a slot and a channel')
    elif slot is not None or channel is not None:
        raise ValueError('Only handoff and scripts accept slot and channel')
    profile = read(folder/'product.json')
    if not profile or profile.get('demo'):
        raise ValueError('Use a real product profile')
    home = private_dir(private_dir(folder/'campaigns')/name)
    request = home/'request.json'
    if source is not None or action == 'init':
        if source is not None and (source.is_symlink() or not source.is_file() or source.stat().st_size > 256000):
            raise ValueError('Use a local campaign JSON file up to 256 KB')
        data = read(source) if source is not None else template(profile)
        if not isinstance(data, dict) or data.get('product') != profile['name']:
            raise ValueError('Input must name the selected product')
        normalize(profile, data)
        if request.is_symlink():
            raise ValueError('Unexpected campaign link')
        if request.exists():
            if action == 'init' or read(request) != data:
                raise ValueError('Campaign exists. Edit its private request or choose a new slug.')
        else:
            with request.open('x', encoding='utf8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)
                f.write('\n')
    if not request.is_file() or request.stat().st_size > 256000:
        raise ValueError('Initialize the campaign or provide --input')
    raw = read(request)
    if not isinstance(raw, dict) or raw.get('product') != profile['name']:
        raise ValueError('Request must name the selected product')
    brief, questions = normalize(profile, raw)
    if questions:
        if action in ('handoff','scripts'):
            raise ValueError('Complete the campaign brief first')
        return dict(methodology_version=METHOD_VERSION, status='needs_input', request=str(request), questions=questions,
                    choices=dict(goals=GOALS, formats_by_direction=DIRECTIONS,
                                 platforms=['tiktok','instagram']), production_allowed=False)
    plan = route(folder, profile, brief)
    ads = plan.pop('advertising', None)
    extra = {}
    summary = {}
    if ads is not None:
        from .ad_report import render_ads
        sheet = score(home, brief, plan, ads)
        summary = dict(idea_decisions=ads['counts'], shortlist=ads['shortlist'], stale_slots=ads['stale_slots'])
        plan.update(summary)
        extra = {'advertising.json':ads, 'advertising.html':render_ads(brief, plan, ads),
                 'ad-review-template.json':sheet}
        if ads['shortlist']:
            from .scripts import copy_template
            extra['script-template.json'] = copy_template(sheet, ads)
    html = render(brief, plan, ads)
    revision = digest([profile, raw, brief, plan, html] + ([extra] if extra else []))[:20]
    dest = home/revision
    outputs = {'brief.json': brief, 'route.json': plan, 'index.html': html, **extra}
    if dest.is_symlink():
        raise ValueError('Unexpected revision link')
    if dest.exists():
        for filename, expected in outputs.items():
            path = dest/filename
            if path.is_symlink() or not path.is_file():
                raise ValueError('Incomplete campaign revision')
            value = path.read_text(encoding='utf8') if filename.endswith('.html') else read(path)
            if value != expected:
                raise ValueError('Campaign output changed. Restore the original revision.')
    elif action in ('handoff','scripts'):
        raise ValueError('No current plan. Run campaign plan and review the new revision.')
    else:
        with tempfile.TemporaryDirectory(dir=home) as temp:
            for filename, value in outputs.items():
                save(Path(temp)/filename, value)
            Path(temp).rename(dest)
    channel = 'reels' if channel == 'instagram' else channel
    workflow = {key: plan[key] for key in ('methodology_version', 'stages', 'optional_stages', 'after_publication', 'review_scope')}
    if action == 'scripts':
        from .scripts import draft
        if 'script-template.json' not in extra:
            raise ValueError('A shortlisted promotional idea is required')
        return draft(folder, dest, profile, brief, plan, ads, extra['script-template.json'], slot, channel)
    if action == 'handoff':
        if channel not in brief['platforms'] or not 1 <= slot <= len(plan['slots']):
            raise ValueError('Slot or channel is outside this campaign')
        chosen = plan['slots'][slot-1]
        target = next(t for t in chosen['targets'] if t['channel'] == channel)
        review = {}
        if ads is not None:
            item = next(i for i in ads['ideas'] if i['slot']==slot and i['channel']==channel)
            ids = list(item['evidence']['examples'])
            counter = (item['evidence']['pattern'] or {}).get('counterexample')
            if counter:
                ids.append(counter)
            review = dict(idea_review=item, eligible_for_owner_selection=item['decision']=='shortlist',
                          next_action=item['next_action'], examples=[ads['channels'][channel]['posts'][key] for key in ids])
        return dict(revision=revision, engine=plan['engine'], status=plan['status'],
                    brief={k:v for k,v in brief.items() if k != 'assignments'},
                    assignment=dict(chosen, targets=[target]), checks=plan['checks'], measurement=plan['measurement'],
                    production_allowed=False, **workflow, **review)
    if 'script-template.json' in extra:
        summary['script_template'] = str(dest/'script-template.json')
    if ads is not None:
        summary.update(advertising=str(dest/'advertising.html'), evidence=str(dest/'advertising.json'),
                       review_template=str(dest/'ad-review-template.json'))
    return dict(status=plan['status'], revision=revision, engine=plan['engine'],
                videos=brief['videos'], channels=brief['platforms'],
                needs_evidence=[s['slot'] for s in plan['slots'] if any(t['missing'] for t in s['targets'])],
                request=str(request), brief=str(dest/'brief.json'), route=str(dest/'route.json'),
                report=str(dest/'index.html'), production_allowed=False, **workflow, **summary)


if __name__ == '__main__':
    sys.addaudithook(offline)
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('folder', type=Path)
    parser.add_argument('action', choices=['init','plan','handoff','scripts'])
    parser.add_argument('name')
    parser.add_argument('--input', type=Path)
    parser.add_argument('--slot', type=int, action='append')
    parser.add_argument('--channel')
    args = parser.parse_args()
    try:
        if args.action != 'scripts' and args.slot is not None:
            if len(args.slot) != 1:
                raise ValueError('Select a single slot for handoff')
            args.slot = args.slot[0]
        result = run(args.folder.resolve(), args.action, args.name, args.input, args.slot, args.channel)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, TypeError, KeyError) as error:
        parser.exit(1, f'Campaign stopped: {error}\n')
