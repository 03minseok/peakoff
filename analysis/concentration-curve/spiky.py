# -*- coding: utf-8 -*-
"""스파이크형 장소 실측 — "특정 날짜에만 자기 최성수기를 찍고 평소엔 한적해 보이는 곳"이 얼마나 되나.

⚠️ 검증용이다. 추가 호출 없음 — measure.py가 남긴 snapshots/(2026-09-15)와
   analysis/place-scale/b2-runs/20260914_234313/snapshots/*/diagnosis.json(서버가 이름 매칭한 id별 한적도)을 읽는다.

■ 왜 재나
집중률 100은 그 장소의 최성수기다. 최성수기가 절대적으로 큰 곳이라면 평소(집중률 30~60)에도
사람이 많을 수 있는데, 화면에는 한적도 40~70 = "보통"·"한적"으로 보인다.
절대 인원 자료가 없어 "실제로 몇 명인가"는 못 잰다. 대신 둘을 잰다:
  A. 그런 모양(평소 낮음 + 특정 날 최성수기)의 장소가 몇 곳인가  ← 집중률만으로 잴 수 있다
  B. 그중 규모가 큰 곳이 몇 곳인가                              ← 데이터랩 검색순위 등급(소·중·대)과 교차

■ 숫자를 보기 전에 정한 말 (나중에 갖다 붙이지 않기 위해)
  · 평일        = 월~금에서 공휴일·연휴를 뺀 날
  · 피크를 찍는다 = 창 안에서 집중률 max ≥ 90 (자기 최성수기의 90% 이상)
  · 평소        = 평일 집중률의 중앙값
  · 스파이크형   = 피크를 찍고, 평소가 65 이하(= 평소 한적도 35 이상 → 화면에 보통·한적)
  · 그중 센 것   = 평소가 35 이하(= 평소 한적도 65 이상 → 화면에 한적 배지)
  · 규모 등급    = scale-grades.json (3 대형 · 2 중형 · 1 소형 · 없으면 미상)
"""
import collections, datetime, glob, io, json, os, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
LINKED = os.path.join(ROOT, 'analysis/place-scale/b2-runs/20260914_234313/snapshots')
GRADES = os.path.join(ROOT, 'backend/src/main/resources/scale-grades.json')

PEAK = 90.0          # 자기 최성수기의 90% 이상
CALM_C = 65.0        # 집중률 65 이하 = 한적도 35 이상 = 보통·한적
QUIET_C = 35.0       # 집중률 35 이하 = 한적도 65 이상 = 한적 배지
HOLIDAY = {'20260924', '20260925', '20260926', '20260927', '20261003', '20261004', '20261005', '20261009'}
GRADE_NAME = {3: '대형', 2: '중형', 1: '소형', 0: '미상'}


def weekday(d):
    s = d.replace('-', '')
    dt = datetime.date(int(s[:4]), int(s[4:6]), int(s[6:]))
    return s not in HOLIDAY and dt.weekday() < 5


def pct(n, d):
    return f'{100 * n / d:.1f}%' if d else '-'


# ── A. 이름 기준 (내 스냅샷, 2026-09-15 창) ───────────────────────────────
rows = []
for path in sorted(glob.glob(os.path.join(HERE, 'snapshots', '*-2026-09-15.json'))):
    snap = json.load(io.open(path, encoding='utf-8'))
    for name, byday in snap['data'].items():
        rows.append((snap['meta']['name'], name, byday))

print('== A. 집중률 프로필 모양 (관광지 이름 기준 · 2026-09-15 창 30일)\n')
print(f'대상 관광지 {len(rows):,}곳 (지역 {len({r[0] for r in rows})}곳)')

prof = []
for region, name, byday in rows:
    vals = list(byday.values())
    wd = [c for d, c in byday.items() if weekday(d)]
    if not wd:
        continue
    mx, med = max(vals), statistics.median(wd)
    prof.append({
        'region': region, 'name': name, 'max': mx, 'usual': med,
        'peak_days': sum(1 for c in vals if c >= PEAK),
        'calm_days': sum(1 for c in vals if c <= CALM_C),
        'quiet_days': sum(1 for c in vals if c <= QUIET_C),
        'spiky': mx >= PEAK and med <= CALM_C,
        'very': mx >= PEAK and med <= QUIET_C,
        'amp': mx - med,
    })

n = len(prof)
spiky = [p for p in prof if p['spiky']]
very = [p for p in prof if p['very']]
peaked = [p for p in prof if p['max'] >= PEAK]
print(f'피크(≥90)를 한 번이라도 찍는 곳       {len(peaked):4d}곳 {pct(len(peaked), n)}')
print(f'  그중 평소(평일 중앙)가 65 이하      {len(spiky):4d}곳 {pct(len(spiky), n)}  ← 스파이크형')
print(f'  그중 평소가 35 이하(평소 한적 배지)  {len(very):4d}곳 {pct(len(very), n)}  ← 센 것')
print(f'피크를 안 찍는 곳                     {n - len(peaked):4d}곳 {pct(n - len(peaked), n)}')

print('\n스파이크형의 속')
if spiky:
    print(f'  평소 집중률 중앙 {statistics.median([p["usual"] for p in spiky]):.1f} · '
          f'진폭(max−평소) 중앙 {statistics.median([p["amp"] for p in spiky]):.1f}')
    pk = collections.Counter(min(p['peak_days'], 6) for p in spiky)
    print('  피크 일수:', ' · '.join(f'{k}일 {pk[k]}곳' for k in sorted(pk)), '(6 = 6일 이상)')
    print(f'  30일 중 보통·한적으로 보이는 날 중앙 {statistics.median([p["calm_days"] for p in spiky]):.0f}일 · '
          f'한적 배지로 보이는 날 중앙 {statistics.median([p["quiet_days"] for p in spiky]):.0f}일')

print('\n지역별')
print(f'{"지역":6s} {"대상":>5s} {"피크":>7s} {"스파이크형":>11s} {"센 것":>8s}')
for region in dict.fromkeys(p['region'] for p in prof):
    sub = [p for p in prof if p['region'] == region]
    print(f'{region:6s} {len(sub):5d} {pct(sum(1 for p in sub if p["max"] >= PEAK), len(sub)):>7s} '
          f'{pct(sum(1 for p in sub if p["spiky"]), len(sub)):>11s} '
          f'{pct(sum(1 for p in sub if p["very"]), len(sub)):>8s}')

obs = sum(len(b) for _, _, b in rows)
spiky_names = {(p['region'], p['name']) for p in spiky}
calm_all = sum(1 for _, _, b in rows for c in b.values() if c <= CALM_C)
quiet_all = sum(1 for _, _, b in rows for c in b.values() if c <= QUIET_C)
calm_spiky = sum(1 for r, nm, b in rows if (r, nm) in spiky_names for c in b.values() if c <= CALM_C)
quiet_spiky = sum(1 for r, nm, b in rows if (r, nm) in spiky_names for c in b.values() if c <= QUIET_C)
print(f'\n관측 {obs:,}건 중')
print(f'  보통·한적으로 보이는 칸 {calm_all:,}건 — 그중 스파이크형 장소의 칸 {calm_spiky:,}건 ({pct(calm_spiky, calm_all)})')
print(f'  한적 배지 칸         {quiet_all:,}건 — 그중 스파이크형 장소의 칸 {quiet_spiky:,}건 ({pct(quiet_spiky, quiet_all)})')

# ── B. 규모 등급 교차 (장소 id 기준) ──────────────────────────────────────
print('\n\n== B. 규모 등급 교차 (장소 id 기준 · 2026-09-14 창 30일, 서버가 이름 매칭한 값)\n')
grades_doc = json.load(io.open(GRADES, encoding='utf-8'))['regions']
linked = []
for region, doc in grades_doc.items():
    path = os.path.join(LINKED, region, 'diagnosis.json')
    if not os.path.exists(path):
        continue
    diag = json.load(io.open(path, encoding='utf-8'))
    for pid, byday in diag['quiet'].items():
        wd = [q for d, q in byday.items() if weekday(d)]
        if not wd:
            continue
        qs = list(byday.values())
        linked.append({
            'region': region, 'id': pid, 'grade': doc['grades'].get(pid, 0),
            'min_q': min(qs), 'usual_q': statistics.median(wd), 'days': len(qs),
            'peak_days': sum(1 for q in qs if q <= 100 - PEAK),
            'quiet_days': sum(1 for q in qs if q >= 100 - QUIET_C),
            'calm_days': sum(1 for q in qs if q >= 100 - CALM_C),
        })
for p in linked:
    p['spiky'] = p['min_q'] <= 100 - PEAK and p['usual_q'] >= 100 - CALM_C
    p['very'] = p['min_q'] <= 100 - PEAK and p['usual_q'] >= 100 - QUIET_C

m = len(linked)
print(f'예측이 이어진 장소 {m:,}곳 (지역 {len({p["region"] for p in linked})}곳) · '
      f'등급 있는 곳 {sum(1 for p in linked if p["grade"]):,}곳')
print(f'\n{"등급":6s} {"장소":>5s} {"스파이크형":>11s} {"센 것":>8s} {"한적 배지 일수 중앙":>20s}')
for g in (3, 2, 1, 0):
    sub = [p for p in linked if p['grade'] == g]
    if not sub:
        continue
    print(f'{GRADE_NAME[g]:6s} {len(sub):5d} '
          f'{pct(sum(1 for p in sub if p["spiky"]), len(sub)):>11s} '
          f'{pct(sum(1 for p in sub if p["very"]), len(sub)):>8s} '
          f'{statistics.median([p["quiet_days"] for p in sub]):>19.0f}일')

big = [p for p in linked if p['grade'] == 3]
big_spiky = [p for p in big if p['spiky']]
big_very = [p for p in big if p['very']]
print(f'\n⚠️ 가장 걱정되는 칸 — 대형인데 평소엔 보통·한적으로 보이는 곳: {len(big_spiky)}곳 '
      f'(대형 {len(big)}곳의 {pct(len(big_spiky), len(big))} · 이어진 장소 전체의 {pct(len(big_spiky), m)})')
print(f'   그중 평소가 한적 배지인 곳: {len(big_very)}곳')
if big:
    days = sum(p['quiet_days'] for p in big)
    cells = sum(p['days'] for p in big)
    print(f'   대형 {len(big)}곳이 30일 동안 한적 배지를 다는 칸: {days:,}칸 (대형 관측 {cells:,}칸의 {pct(days, cells)})')

names = {}
for region in grades_doc:
    cat = os.path.join(LINKED, region, 'catalog_items.json')
    if os.path.exists(cat):
        for it in json.load(io.open(cat, encoding='utf-8')):
            names[it['contentid']] = it['title']
print('\n※ 대형 스파이크형 — 평소 한적도가 높은 순 (최대 20곳)')
for p in sorted(big_spiky, key=lambda x: -x['usual_q'])[:20]:
    print(f'  {p["region"]:10s} {names.get(p["id"], p["id"])[:24]:24s} 평소 한적도 {p["usual_q"]:5.1f} · '
          f'최저 {p["min_q"]:3d} · 한적 배지 {p["quiet_days"]:2d}일 · 최성수기 {p["peak_days"]}일')

# ── C. 이 장소들이 실제로 대안 카드에 얼마나 뜨나 ────────────────────────
# b2-runs/20260914_234313 의 노출 실측(자리마다 40회 뽑기)과 위 분류를 맞댄다.
print('\n\n== C. 대안 카드 노출과의 교차 (같은 run의 exposure_*.csv · 자리마다 40회)\n')
import csv
RUN = os.path.join(ROOT, 'analysis/place-scale/b2-runs/20260914_234313')
shape = {(p['region'], p['id']): p for p in linked}
slug = {'경주시': 'gyeongju', '제주시': 'jeju', '서귀포시': 'seogwipo', '속초시': 'sokcho', '태안군': 'taean',
        '춘천시': 'chuncheon', '가평군': 'gapyeong', '충주시': 'chungju', '통영시': 'tongyeong', '남원시': 'namwon'}
buckets = collections.Counter()
total = 0
for path in sorted(glob.glob(os.path.join(RUN, 'exposure_*.csv'))):
    for row in csv.DictReader(io.open(path, encoding='utf-8-sig')):
        region = slug.get(row['region'])
        if region is None:
            continue
        e = int(row['exposures_B2'])
        total += e
        p = shape.get((region, row['place_id']))
        g = int(row['scale_grade'] or 0)
        key = (GRADE_NAME[g], '스파이크형' if (p and p['spiky']) else '그 밖')
        buckets[key] += e
if total:
    print(f'대안으로 뜬 칸 {total:,}회 (B2 관문 적용 뒤)')
    for g in ('대형', '중형', '소형', '미상'):
        a, b = buckets[(g, '스파이크형')], buckets[(g, '그 밖')]
        print(f'  {g:4s} 스파이크형 {a:7,d} {pct(a, total):>6s} · 그 밖 {b:7,d} {pct(b, total):>6s}')
    big_sp = buckets[('대형', '스파이크형')]
    print(f'\n⚠️ 대형 스파이크형이 대안 카드를 차지하는 비율: {pct(big_sp, total)}')
