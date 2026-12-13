"""Post hoc only. Compare saved graphs in both directions without a router or scorer."""
from collections import Counter
import gzip
import json
from pathlib import Path

from experiment import graph, require

HERE = Path(__file__).resolve().parent


def canonical(row, dag):
    # Commit indices and factory owner strings encode timestamps. Match each
    # non-Commit event by identity and occurrence, independent of time labels.
    seen, key, starts = Counter(), {}, {}
    for i, event in enumerate(row['timeline']['events']):
        if event['action'] == 'commit':
            continue
        data = {k: v for k, v in event.items() if k not in ('start', 'end', 'owner')}
        data['duration'] = event['end'] - event['start']
        identity = json.dumps(data, sort_keys=True)
        seen[identity] += 1
        name = (identity, seen[identity])
        key[str(i)] = name
        starts[name] = event['start']
    require(key.keys() == dag['nodes'].keys(), 'node mismatch')
    return key, starts


def swap(row, dag, trigger, new_lag):
    keys, recorded = canonical(row, dag)
    edges, normalized = [], Counter()
    for e in dag['edges']:
        kind, lag = e['kind'], e['lag']
        if kind == trigger:
            a, b = dag['nodes'][e['from']], dag['nodes'][e['to']]
            require((a['action'], b['action'], a['duration'], lag) ==
                    ('cx', 'prepare_magic', 2, 2-new_lag), 'unexpected trigger')
            kind, lag = 'supply_trigger', new_lag
        edges.append(dict(e, lag=lag))
        normalized[keys[e['from']], keys[e['to']], kind,
                   None if kind == 'supply_trigger' else lag] += 1
    changed = graph.longest(dag['nodes'], edges)
    predicted = {keys[k]: v for k, v in changed['starts'].items()}
    return recorded, normalized, predicted, changed['makespan']


def inspect(raw, proofs):
    demand = proofs['demand']['dag']
    overlap = proofs['overlap']['dag']
    a, left, predict_b, end_b = swap(raw['demand0'], demand, 'ready', 0)
    b, right, predict_a, end_a = swap(raw['overlap0'], overlap, 'cx_launch', 2)
    require(left == right, 'non-trigger differences in precedence or leases')
    require(predict_b == b and predict_a == a, 'start mismatch')
    require((end_a, end_b) == (demand['makespan'], overlap['makespan']), 'finish mismatch')
    return dict(events=len(a), edges=left.total(), changed_edges=sum(
        n for (_, _, kind, _), n in left.items() if kind == 'supply_trigger'),
        demand_graph_at_launch=end_b, overlap_graph_at_completion=end_a)


def load(name):
    return json.loads(gzip.decompress((HERE / (name + '.json.gz')).read_bytes()))


def chart(raw):
    """Draw the first T-dagger chain directly from recorded primitive events."""
    ink, blue, teal = '#132e48', '#275989', '#006e65'
    pieces = ['<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="558" viewBox="0 0 1120 558">',
              '<title>Simon n6 首次 T† 運送與製備的兩條時間軸</title>',
              '<rect width="1120" height="558" fill="white"/>',
              '<g font-family="Arial, Noto Sans CJK TC, Microsoft JhengHei, sans-serif">']

    def text(x, y, value, size=20, color=ink, anchor='start', weight=400):
        pieces.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
                      f'fill="{color}" text-anchor="{anchor}">{value}</text>')

    def x(t):
        return 211 + (t - 4)*54

    def bar(a, b, ypos, label, color):
        pieces.append(f'<rect x="{x(a)}" y="{ypos}" width="{x(b)-x(a)}" height="40" rx="4" fill="{color}"/>')
        text((x(a)+x(b))/2, ypos+27, label, 19, 'white', 'middle', 700)

    times = [raw[m+'0']['timeline'] for m in ('demand', 'overlap')]
    a, b = [t['time_step'] for t in times]
    text(35, 39, 'DASCOT    /    SIMON n6     •     TA TIME STEPS', 17, teal, weight=700)
    text(35, 87, '讓製備與 CNOT 同時開始', 34, weight=700)
    text(1082, 87, f'全電路  {a} → {b} 步    (−{(a-b)/a:.1%})', 30, teal, 'end', 700)
    text(35, 131, '第一個 T† 的局部時間軸', 20)
    text(1082, 131, '同一座工廠 53　·　運送路徑 53 → 52 → 61', 19, ink, 'end')
    for n in range(4, 20):
        pieces.append(f'<path d="M{x(n)} 180 V450" stroke="#dde5ec" stroke-width="1.5"/>')
        text(x(n), 169, n, 17, '#466079', 'middle')
    text(35, 169, '時間（步）', 17, '#466079')
    for t, offset, label in zip(times, [192, 342], ['等待 CNOT 完成', 'CNOT 開始即製備']):
        events = t['events']
        cx = next(e for e in events if e.get('source_id') == 9)
        prep = next(e for e in events if e['action'] == 'prepare_magic')
        m1, m2, inj = [e for e in events if e.get('source_id') == 10]
        require((prep['factory'], m1['from_tile'], m1['to_tile'], m2['to_tile'], inj['action']) ==
                (53, 53, 52, 61, 'tdg'), 'illustration path')
        text(35, offset+27, label, 19, ink, weight=700)
        text(35, offset+77, '工廠 53', 18, teal)
        bar(cx['start'], cx['end'], offset, 'CNOT', blue)
        bar(prep['start'], prep['end'], offset+50, '製備 magic state　10 步', teal)
        bar(m1['start'], m2['end'], offset, '運送', '#705394')
        bar(inj['start'], inj['end'], offset, 'T†', '#a4461a')
        text(x(inj['end']), offset+77, f"第 {inj['end']} 步完成", 18, ink, 'middle', 700)
    pieces.append('<path d="M35 470 H1082" stroke="#cbd6e1"/>')
    text(35, 510, '14 份製備都需要 10 步。全電路的一條最長路徑經過 8 次製備觸發，合計縮短 16 步。', 21, ink, weight=700)
    text(35, 541, '圖中只放大首次注入。兩組均從空庫存出發，T† 須等 CNOT、製備及運送全部完成。', 18, '#466079')
    return '\n'.join(pieces + ['</g></svg>', ''])


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--svg', type=Path, help='write only to a new path')
    args = parser.parse_args()
    raw, proof = load('raw'), load('proof')
    print(inspect(raw, proof))
    svg = chart(raw)
    if args.svg:
        with args.svg.open('x', encoding='utf-8') as f:
            f.write(svg)
    else:
        require(svg == (HERE / 'timing.svg').read_text(encoding='utf-8'), 'chart')
