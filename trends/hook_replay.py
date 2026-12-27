"""Re-evaluate the first three seconds from a saved analysis without loading a model."""
import argparse
import json
import re
from pathlib import Path

from campaign.scripts import fingerprint
from . import hook_lab, opening
from .storage import read


def classify(review):
    track = review['tracks'][review['primary']]
    role = track[0]['role']
    if role in ('Запрет','Подсказка','Конфликт','Вопрос','Личный опыт'):
        return {'Запрет':'warning','Подсказка':'curiosity','Конфликт':'problem',
                'Вопрос':'question','Личный опыт':'personal'}[role]
    if len(review['tracks']['scene']) > 1 and review['motion']['interactions']:
        return 'demo'
    if review['motion']['segments']:
        return 'gesture'
    return 'demo' if review['motion']['interactions'] else None


def review(data, profile):
    if data.get('partial'):
        return None
    rows = opening.window(data['evidence'],data['duration'])
    sample = opening.request(rows,profile.get('language','en'),data['duration'])
    if not sample:
        return None
    sample, report = hook_lab.separate(sample,rows,data.get('opening_details',{}))
    technique = classify(report)
    if not technique:
        return None
    scene = report['tracks']['scene'][0]
    refs = [scene['ref']]
    text = scene['text']
    if report['primary'] != 'scene':
        source = report['tracks'][report['primary']][0]
        refs.append(source['ref'])
        text += ' · '+hook_lab.LABELS[report['primary']]+' — '+source['text']
    if technique == 'gesture':
        first = report['motion']['segments'][0]
        refs.extend(first['refs'])
        text += ' · '+first['text']
    elif len(report['tracks']['scene']) > 1:
        last = report['tracks']['scene'][-1]
        text += ' · '+last['text']
        refs.append(last['ref'])
    item = dict(kind='hook', text=text, refs=refs, level='hypothesis')
    report.update(status='ok',engine='rules',technique=technique,
                  included=[r[0] for r in sample['evidence']],
                  retention=hook_lab.hypothesis(technique,item,'',sample['evidence']))
    report['experiment']=hook_lab.drafts(lambda _: {},profile,report)
    return dict(hook=item,review=report)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('key')
    args=parser.parse_args()
    if not re.fullmatch('[0-9a-f]{20}',args.key):
        parser.error('Invalid report ID')
    path=args.folder/'trends'/'analysis'/args.key/'analysis.json'
    if path.resolve().parent.parent != (args.folder/'trends'/'analysis').resolve():
        parser.error('Unexpected report path')
    data=read(path)
    if not data or fingerprint(data)!=args.key:
        parser.error('Missing or changed report')
    print(json.dumps(review(data,read(args.folder/'product.json')),ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
