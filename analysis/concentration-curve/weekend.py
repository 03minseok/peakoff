# -*- coding: utf-8 -*-
"""척도가 일회성 이벤트로 갈린 장소가 있는가 — 주말에도 안 오르는 곳 찾기.

⚠️ 검증용. 공사 추가 호출 없음 — measure.py가 남긴 snapshots/(2026-09-15)와
   b2-runs/20260914_234313 의 id별 한적도(대형 스파이크형 73곳과 겹치는지 보려고)를 읽는다.

■ 가설
관광지는 보통 주말에 오른다. 주말에도 집중률이 낮게 머무는 곳은 그 장소의 100(자기 최성수기)이
주말이 아니라 일회성 이벤트로 찍혔을 수 있다. 그러면 평상시 값이 과도하게 낮게 나와
실제로는 사람이 있는데 "한적"으로 표시된다.

■ 숫자를 보기 전에 정한 말
  · 평일   = 월~금에서 공휴일·연휴를 뺀 날 (9/24·25 추석 · 10/5 대체 · 10/9 한글날 제외)
  · 주말   = 토·일 (연휴의 토·일 포함)
  · 휴일   = 공휴일인 평일 (9/24 목 · 9/25 금 · 10/5 월 · 10/9 금)
  · 피크   = 창 안 집중률 max ≥ 90
  · 의심   = 피크를 찍었는데 주말 중앙값 < 70
  · 비율   = 주말 중앙값 ÷ 평일 중앙값. 1.0 근처면 요일 패턴이 아예 없다는 뜻
"""
import collections, datetime, glob, io, json, os, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
LINKED = os.path.join(ROOT, 'analysis/place-scale/b2-runs/20260914_234313/snapshots')
GRADES = os.path.join(ROOT, 'backend/src/main/resources/scale-grades.json')

PEAK = 90.0
WEEKEND_LOW = 70.0      # 주말 중앙값이 이보다 낮으면 "주말에도 안 오른다"
HOLIDAY = {'20260924', '20260925', '20260926', '20260927', '20261003', '20261004', '20261005', '20261009'}
WD = '월화수목금토일'


def kind(d):
    s = d.replace('-', '')
    dt = datetime.date(int(s[:4]), int(s[4:6]), int(s[6:]))
    if dt.weekday() >= 5:
        return '주말'
    return '휴일' if s in HOLIDAY else '평일'


def pct(n, d):
    return f'{100 * n / d:.1f}%' if d else '-'


def profile(byday, get=lambda v: v):
    out = {}
    for label in ('평일', '주말', '휴일'):
        vals = [get(v) for d, v in byday.items() if kind(d) == label]
        out[label] = statistics.median(vals) if vals else None
    out['max'] = max(get(v) for v in byday.values())
    out['maxdate'] = max(byday.items(), key=lambda kv: get(kv[1]))[0]
    return out


# ── 수집 (이름 기준, 2026-09-15 창) ─────────────────────────────────────
places = []
for path in sorted(glob.glob(os.path.join(HERE, 'snapshots', '*-2026-09-15.json'))):
    snap = json.load(io.open(path, encoding='utf-8'))
    for name, byday in snap['data'].items():
        p = profile(byday)
        p.update(region=snap['meta']['name'], name=name,
                 ratio=(p['주말'] / p['평일']) if p['평일'] else None)
        places.append(p)

n = len(places)
print(f'대상 관광지 {n:,}곳 · 지역 {len({p["region"] for p in places})}곳 · 창 2026-09-15~10-14\n')

# ── 1. 주말 집중률 중앙값 분포 ──────────────────────────────────────────
print('## 1. 장소별 주말(토·일) 집중률 중앙값 분포')
h = collections.Counter(min(int(p['주말'] // 10), 9) for p in places)
for b in range(10):
    print(f'  [{b*10:3d},{b*10+10:3d}{"]" if b == 9 else ")"} {h[b]:4d}곳 {pct(h[b], n):>6s}  {"█" * int(round(60*h[b]/n))}')
ws = sorted(p['주말'] for p in places)
print(f'  중앙 {statistics.median(ws):.1f} · p10 {ws[n//10]:.1f} · p90 {ws[9*n//10]:.1f}')
print(f'  평일 중앙값의 중앙 {statistics.median([p["평일"] for p in places]):.1f} · '
      f'휴일 중앙값의 중앙 {statistics.median([p["휴일"] for p in places]):.1f}')

# ── 2. 의심 장소 ────────────────────────────────────────────────────────
peaked = [p for p in places if p['max'] >= PEAK]
susp = [p for p in peaked if p['주말'] < WEEKEND_LOW]
print(f'\n## 2. 피크(≥90)를 찍었는데 주말 중앙값 < {WEEKEND_LOW:.0f}')
print(f'  피크 장소 {len(peaked)}곳 중 {len(susp)}곳 ({pct(len(susp), len(peaked))}) · 전체의 {pct(len(susp), n)}')
by_region = collections.Counter(p['region'] for p in susp)
print('  지역별:', ' · '.join(f'{r} {by_region[r]}' for r in sorted(by_region, key=lambda r: -by_region[r])) or '없음')

# ── 3. 주말/평일 비율 ───────────────────────────────────────────────────
print('\n## 3. 주말 ÷ 평일 비율 분포')
print(f'{"구간":>12s} {"전체":>10s} {"피크 장소":>10s} {"의심 장소":>10s}')
edges = [(0, 0.9), (0.9, 1.1), (1.1, 1.3), (1.3, 1.6), (1.6, 2.0), (2.0, 3.0), (3.0, 99)]
for lo, hi in edges:
    a = [p for p in places if p['ratio'] is not None and lo <= p['ratio'] < hi]
    b = [p for p in peaked if p['ratio'] is not None and lo <= p['ratio'] < hi]
    c = [p for p in susp if p['ratio'] is not None and lo <= p['ratio'] < hi]
    label = f'{lo:.1f}~{hi:.1f}' if hi < 99 else f'{lo:.1f}+'
    print(f'{label:>12s} {len(a):5d} {pct(len(a), n):>5s} {len(b):5d} {pct(len(b), len(peaked)):>5s} '
          f'{len(c):5d} {pct(len(c), max(len(susp),1)):>5s}')
flat = [p for p in peaked if p['ratio'] is not None and 0.9 <= p['ratio'] < 1.1]
print(f'\n  ⚠️ 요일 패턴이 없는(0.9~1.1) 피크 장소: {len(flat)}곳 = 피크 장소의 {pct(len(flat), len(peaked))}')
print(f'  전체 비율 중앙 {statistics.median([p["ratio"] for p in places if p["ratio"]]):.2f} · '
      f'피크 장소 중앙 {statistics.median([p["ratio"] for p in peaked if p["ratio"]]):.2f} · '
      f'의심 장소 중앙 {statistics.median([p["ratio"] for p in susp if p["ratio"]]):.2f}' if susp else '')

print(f'\n  의심 장소 목록 (주말 중앙 낮은 순, 최대 40곳)')
for p in sorted(susp, key=lambda p: p['주말'])[:40]:
    s = p['maxdate']
    dt = datetime.date(int(s[:4]), int(s[4:6]), int(s[6:]))
    print(f'   {p["region"]:5s} {p["name"][:22]:22s} 평일 {p["평일"]:5.1f} · 주말 {p["주말"]:5.1f} · 휴일 {p["휴일"]:5.1f} · '
          f'비율 {p["ratio"]:4.2f} · max {p["max"]:5.1f} ({s[4:6]}/{s[6:]} {WD[dt.weekday()]})')

# ── 5. max가 찍힌 날짜가 몰려 있나 ──────────────────────────────────────
print('\n## 5. max가 찍힌 날짜')


def maxdate_table(rows, title):
    if not rows:
        print(f'  {title}: 없음')
        return
    c = collections.Counter(p['maxdate'] for p in rows)
    print(f'  {title} (n={len(rows)}) — 상위 8일')
    for d, k in c.most_common(8):
        dt = datetime.date(int(d[:4]), int(d[4:6]), int(d[6:]))
        tag = kind(d)
        print(f'    {d[4:6]}/{d[6:]} {WD[dt.weekday()]} {tag}  {k:4d}곳 {pct(k, len(rows)):>6s}  {"█" * int(round(50*k/len(rows)))}')
    kinds = collections.Counter(kind(p['maxdate']) for p in rows)
    print('    날 종류:', ' · '.join(f'{k} {kinds[k]}곳 {pct(kinds[k], len(rows))}' for k in ('주말', '휴일', '평일')))


maxdate_table(places, '전체 장소')
maxdate_table(susp, '의심 장소')

# 같은 날 여러 장소가 90+ — 지역 축제 의심
print('\n  의심 장소의 max가 같은 날·같은 지역에 몰린 경우 (2곳 이상)')
grp = collections.Counter((p['region'], p['maxdate']) for p in susp)
hits = [(r, d, k) for (r, d), k in grp.most_common() if k >= 2]
if hits:
    for r, d, k in hits[:15]:
        dt = datetime.date(int(d[:4]), int(d[4:6]), int(d[6:]))
        who = [p['name'] for p in susp if p['region'] == r and p['maxdate'] == d]
        print(f'    {r:5s} {d[4:6]}/{d[6:]} {WD[dt.weekday()]} {kind(d)} — {k}곳: {" · ".join(w[:14] for w in who[:6])}')
else:
    print('    없음 — 의심 장소들의 최성수기 날짜가 서로 흩어져 있다')

# ── 4. 대형 스파이크형 73곳과의 겹침 (id 기준으로 다시 잰다) ──────────────
print('\n## 4. "대형 스파이크형 73곳"과 겹치나 (id 기준 · 2026-09-14 창)')
grades_doc = json.load(io.open(GRADES, encoding='utf-8'))['regions']
names = {}
linked = []
for region, doc in grades_doc.items():
    path = os.path.join(LINKED, region, 'diagnosis.json')
    if not os.path.exists(path):
        continue
    for it in json.load(io.open(os.path.join(LINKED, region, 'catalog_items.json'), encoding='utf-8')):
        names[it['contentid']] = it['title']
    diag = json.load(io.open(path, encoding='utf-8'))
    for pid, byday in diag['quiet'].items():
        # 한적도 → 집중률로 되돌려 같은 자로 잰다
        p = profile(byday, get=lambda q: 100 - q)
        if p['평일'] is None or p['주말'] is None:
            continue
        p.update(region=region, id=pid, grade=doc['grades'].get(pid, 0),
                 ratio=p['주말'] / p['평일'] if p['평일'] else None)
        p['usual_q'] = 100 - p['평일']
        p['spiky'] = p['max'] >= PEAK and p['평일'] <= 65
        p['susp'] = p['max'] >= PEAK and p['주말'] < WEEKEND_LOW
        linked.append(p)

big_spiky = [p for p in linked if p['grade'] == 3 and p['spiky']]
susp_l = [p for p in linked if p['susp']]
both = [p for p in big_spiky if p['susp']]
print(f'  id로 이어진 장소 {len(linked)}곳 · 대형 스파이크형 {len(big_spiky)}곳 · 의심(주말도 낮음) {len(susp_l)}곳')
print(f'  ⚠️ 둘 다인 곳: {len(both)}곳 (대형 스파이크형의 {pct(len(both), max(len(big_spiky),1))})')
for p in sorted(both, key=lambda p: p['주말'])[:15]:
    d = p['maxdate'].replace('-', '')
    dt = datetime.date(int(d[:4]), int(d[4:6]), int(d[6:]))
    print(f'    {p["region"]:10s} {names.get(p["id"], p["id"])[:22]:22s} 평일 {p["평일"]:5.1f} · 주말 {p["주말"]:5.1f} · '
          f'비율 {p["ratio"]:4.2f} · max {p["max"]:5.1f} ({d[4:6]}/{d[6:]} {WD[dt.weekday()]} {kind(d)})')
print(f'\n  등급별 의심 비율:', ' · '.join(
    f'{lab} {pct(sum(1 for p in linked if p["grade"] == g and p["susp"]), max(sum(1 for p in linked if p["grade"] == g), 1))}'
    for g, lab in ((3, '대형'), (2, '중형'), (1, '소형'), (0, '미상'))))
