"""Pure growth rules shared with the minimal watcher. No product or I/O imports."""
from datetime import datetime, timedelta


def growth(post, now):
    """Two consecutive comparable intervals, with no interpolated counts."""
    start = post['start']
    if not start or start < now - timedelta(days=7) or start != post['end']:
        return None
    samples = post['samples']
    if not samples:
        return None
    last = max(samples)
    if last > now or last < now - timedelta(hours=24) or last in post['imprecise']:
        return None
    newer = samples[last][0]
    times = [last]
    for t in sorted(samples, reverse=True):
        if t in post.get('disputed', ()):
            return None
        if t in post['imprecise'] or samples[t][1] != samples[last][1] or t < start:
            continue
        if t < last and samples[t][0] > newer:
            return None
        newer = samples[t][0]
        if times[-1]-t >= timedelta(hours=1):
            times.append(t)
            if len(times) == 3:
                break
    if len(times) < 3:
        return None
    times.reverse()
    rates = []
    for a,b in zip(times,times[1:]):
        hours = (b-a).total_seconds()/3600
        delta = samples[b][0]-samples[a][0]
        if hours > 24 or delta < 0:
            return None
        rates.append(delta/hours)
    # Do not call a restart from zero an infinite increase.
    ratio = rates[1]/rates[0] if rates[0] else None
    return dict(times=[t.isoformat() for t in times], counts=[samples[t][0] for t in times],
                provider=samples[last][1], before=rates[0], after=rates[1], ratio=ratio,
                accelerating=bool(ratio and ratio >= 1.5 and delta >= 5))


def crossing(state, evidence):
    """Consume a strictly newer, comparable reading. Gaps never rearm an alert."""
    when = datetime.fromisoformat(evidence['times'][-1])
    if state.get('last') and when <= datetime.fromisoformat(state['last']):
        return False
    rising = evidence['accelerating']
    notify = rising and not state.get('rising') and (
        not state.get('sent') or when - datetime.fromisoformat(state['sent']) >= timedelta(days=1))
    state.update(last=when.isoformat(), rising=rising)
    if notify:
        state['sent'] = state['last']
    return notify
