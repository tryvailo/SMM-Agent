"""Optional, project-local companion for custom editorial review cuts."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess

from reel_bundle import fingerprint
from production.reel_plan import assess, validate, schedule, words, require, FPS


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def run(args):
    profile, data = read(args.profile), read(args.brief)
    result = assess(data, profile)
    if args.mode == 'idea':
        print(json.dumps(result))
        return
    from production.reel_cut import preview, record, export
    base = args.profile.resolve().parent
    validate(data, profile, base)
    require(not args.takes or ('montage' in profile and args.mode == 'render'
                              and not args.voice_provider and not args.voice),
            'Use --takes alone for a montage render')
    from production.reel_ending import end_voice
    ending = end_voice(profile, base)
    timeline = schedule(data, profile, ending=ending)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    save(out/'brief.json', data)
    save(out/'profile.json', profile)
    save(out/'idea.json', result)
    save(out/'sources.json', data['sources'])
    panels = out/'panels'
    panels.mkdir()
    preview(data, profile, base, timeline, panels)
    voice = None
    if args.mode == 'render':
        for tool in (['ffmpeg', 'ffprobe'] + ([] if args.takes else ['node'])):
            require(shutil.which(tool), f'Missing dependency: {tool}')
        timeline, voice, srt = record(data, profile, timeline, out, args, ending=ending)
    save(out/'timeline.json', timeline)
    if voice:
        if 'montage' in profile:
            measured = out/'recorded-panels'
            measured.mkdir()
            preview(data, profile, base, timeline, measured)
        final = out/'final'
        final.mkdir()
        export(data, profile, base, timeline, final)
        (final/'subtitles.srt').write_text(srt)
        (final/'script.txt').write_text('\n'.join(c['text'] for s in timeline for c in s['cues'])+'\n')
        (final/'post.txt').write_text(words(data['post'])+'\n')
        credits = [f"{s['credit']} · {s['locator']} · {s['rights']} · {s['limits']}"
                   for s in data['sources'].values()]
        credits.append(f"Synthetic speech · {voice['provider']} · {voice['voice']}")
        if ending is not None:
            credits.append('Closing voice · ' + words(profile['montage']['endVoice']['credit']))
        (final/'Credits.md').write_text('\n\n'.join(credits)+'\n')
    report = dict(title=data['title'], format=data['format'], project=profile['name'],
                  timing='recorded' if voice else 'estimated', frames=timeline[-1]['end'],
                  seconds=timeline[-1]['end']/FPS, narration=voice, editorial='pending',
                  technical='decoded' if voice else 'preview', publication='private review only')
    if ending is not None:
        report['endVoice'] = profile['montage']['endVoice']
    if voice:
        if 'montage' in profile:
            from production.reel_audit import audit
            report['audit'] = audit(data, profile, base, timeline, final)
        report['files'] = fingerprint(final)
        report['catalog'] = profile['catalog']
    save(out/'report.json', report)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('idea', 'plan', 'render'))
    parser.add_argument('profile', type=Path)
    parser.add_argument('brief', type=Path)
    parser.add_argument('out', type=Path, nargs='?')
    parser.add_argument('--voice-provider', choices=('local', 'openai'))
    parser.add_argument('--voice')
    parser.add_argument('--takes', type=Path, help='Replay a checked takes.json without synthesis')
    args = parser.parse_args()
    if args.mode != 'idea' and not args.out:
        parser.error('Supply a new output directory')
    try:
        run(args)
    except (ValueError, TypeError, IndexError, KeyError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'Reel stopped: {error}\n')
