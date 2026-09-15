# -*- coding: utf-8 -*-
"""집중률 원자료 분포 실측 — 한적도 변환식(선형 100−집중률)을 곡선으로 바꿀 근거가 있는지.

⚠️ 검증용이다. 서비스는 이 파일을 읽지 않는다(공모전 규칙: 데이터는 언제나 OpenAPI 호출).
서비스 지역 11곳의 집중률 예측을 지역당 한 번씩 받아(총 11 호출) snapshots/에 남기고,
같은 날 다시 돌리면 받은 것을 재사용한다.

재는 것 (요청서 순서 그대로):
 1. 집중률 10구간 히스토그램 — 관측 수·비율
 2. 90~100 구간 비율
 3. 상단(80~100)의 1점 단위 모양 — 몰림·공백·계단
 4. 제곱 변환 100 − c²/100 을 적용했을 때 65/35 경계의 배지 분포 변화

판단 기준은 숫자를 보기 전에 적어 둔 것이다: 90~100이 5% 미만이고 특이점이 없으면 선형 유지.
"""
import collections, datetime, io, json, math, os, re, statistics, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(HERE, 'snapshots'); os.makedirs(OUT, exist_ok=True)
TODAY = datetime.date.today().isoformat()

# SupportedRegion과 같은 순서. 집중률 API는 법정동 앞 2자리 / 5자리를 받는다(여수는 46 쪽).
REGIONS = [
    ('경주',    '47', '47130'), ('제주시',  '50', '50110'), ('서귀포시', '50', '50130'),
    ('여수',    '46', '46130'), ('속초',    '51', '51210'), ('태안',    '44', '44825'),
    ('춘천',    '51', '51110'), ('가평',    '41', '41820'), ('충주',    '43', '43130'),
    ('통영',    '48', '48220'), ('남원',    '52', '52190'),
]

cfg = io.open(os.path.join(ROOT, 'backend/src/main/resources/application-local.yml'), encoding='utf-8').read()
KEY = re.search(r'service-key:\s*"([^"]+)"', cfg).group(1)


def fetch(name, area, signgu):
    path = os.path.join(OUT, f'{signgu}-{TODAY}.json')
    if os.path.exists(path):
        return json.load(io.open(path, encoding='utf-8'))
    url = ('https://apis.data.go.kr/B551011/TatsCnctrRateService/tatsCnctrRatedList'
           f'?serviceKey={KEY}&MobileOS=ETC&MobileApp=PEAKOFF&_type=json'
           f'&numOfRows=10000&pageNo=1&areaCd={area}&signguCd={signgu}')
    body = json.loads(urllib.request.urlopen(url, timeout=60).read().decode('utf-8'))['response']['body']
    items = body.get('items') or {}
    items = items.get('item') if isinstance(items, dict) else []
    snap = {}
    for it in items or []:
        snap.setdefault(it['tAtsNm'].strip(), {})[str(it['baseYmd']).strip()] = float(it['cnctrRate'])
    io.open(path, 'w', encoding='utf-8').write(json.dumps(
        {'meta': {'name': name, 'totalCount': body.get('totalCount')}, 'data': snap}, ensure_ascii=False))
    time.sleep(0.4)
    return json.load(io.open(path, encoding='utf-8'))


def level(q):                      # CongestionLevel.fromQuietness — 65/35
    return '한적' if q >= 65 else ('보통' if q >= 35 else '붐빔')


def q_linear(c):  return max(0, min(100, round(100 - c)))
def q_square(c):  return max(0, min(100, round(100 - c * c / 100)))


def pct(n, d): return f'{100 * n / d:5.1f}%' if d else '   - '


# ── 수집 ────────────────────────────────────────────────────────────────
rows = []                          # (region, place, date, c)
print(f'측정일 {TODAY}\n')
for name, area, signgu in REGIONS:
    snap = fetch(name, area, signgu)
    data = snap['data']
    dates = sorted({d for v in data.values() for d in v})
    n = sum(len(v) for v in data.values())
    for place, byday in data.items():
        for d, c in byday.items():
            rows.append((name, place, d, c))
    win = f'{dates[0]}~{dates[-1]} ({len(dates)}일)' if dates else '(비어 있음)'
    print(f'  {name:5s} 관광지 {len(data):4d}곳 · 관측 {n:6,d}건 · 창 {win}')

N = len(rows)
cs = [r[3] for r in rows]
regions_ok = [n for n, *_ in REGIONS if any(r[0] == n for r in rows)]
print(f'\n합계: 지역 {len(regions_ok)}곳 · 관광지 {len({(r[0], r[1]) for r in rows}):,}곳 · 관측 {N:,}건')
print(f'집중률 범위 {min(cs):.1f} ~ {max(cs):.1f} · 평균 {statistics.mean(cs):.1f} · 중앙 {statistics.median(cs):.1f}')
qs = sorted(cs)
def q_at(p): return qs[min(N - 1, int(p * N))]
print(f'분위수 p10 {q_at(.10):.1f} · p25 {q_at(.25):.1f} · p50 {q_at(.50):.1f} · p75 {q_at(.75):.1f} · p90 {q_at(.90):.1f} · p95 {q_at(.95):.1f} · p99 {q_at(.99):.1f}')
uniq = sorted(set(cs))
decimals = collections.Counter(len(repr(c).split('.')[1].rstrip('0')) if '.' in repr(c) else 0 for c in cs)
print(f'고유값 {len(uniq):,}개 · 소수 자릿수 분포 {dict(sorted(decimals.items()))}')

# ── 1. 10구간 히스토그램 ─────────────────────────────────────────────────
print('\n## 1. 집중률 10구간 히스토그램 (마지막 구간만 100 포함)')
bins = collections.Counter(min(int(c // 10), 9) for c in cs)
print(f'{"구간":>8s} {"관측":>8s} {"비율":>7s}  {"":s}')
for b in range(10):
    lo, hi = b * 10, b * 10 + 10
    label = f'[{lo},{hi}{"]" if b == 9 else ")"}'
    bar = '█' * int(round(60 * bins[b] / N))
    print(f'{label:>8s} {bins[b]:8,d} {pct(bins[b], N)}  {bar}')

print('\n지역별 10구간 비율 (%)')
print(f'{"지역":5s} ' + ' '.join(f'{b*10:>5d}' for b in range(10)) + '     n')
for name in regions_ok:
    sub = [c for r0, _, _, c in rows if r0 == name]
    bc = collections.Counter(min(int(c // 10), 9) for c in sub)
    print(f'{name:5s} ' + ' '.join(f'{100*bc[b]/len(sub):5.1f}' for b in range(10)) + f' {len(sub):6,d}')

# ── 2. 90~100 비율 ───────────────────────────────────────────────────────
print('\n## 2. 90~100 구간')
top = [r for r in rows if r[3] >= 90]
print(f'전체: {len(top):,}건 / {N:,}건 = {100*len(top)/N:.2f}%')
places_top = {(r[0], r[1]) for r in top}
places_all = {(r[0], r[1]) for r in rows}
print(f'창 안에서 한 번이라도 90 이상인 관광지: {len(places_top):,}곳 / {len(places_all):,}곳 = {100*len(places_top)/len(places_all):.1f}%')
for name in regions_ok:
    sub = [c for r0, _, _, c in rows if r0 == name]
    k = sum(1 for c in sub if c >= 90)
    pl = len({p for r0, p, _, c in rows if r0 == name and c >= 90})
    print(f'  {name:5s} {k:5,d}건 {pct(k, len(sub))} · 관광지 {pl:3d}곳')

# ── 3. 상단 모양 ─────────────────────────────────────────────────────────
print('\n## 3. 상단 80~100의 1점 단위 모양')
one = collections.Counter(min(int(c), 100) for c in cs)
print(f'{"값":>5s} {"관측":>7s} {"비율":>7s}')
for v in range(80, 101):
    bar = '█' * int(round(200 * one[v] / N))
    print(f'{v:5d} {one[v]:7,d} {pct(one[v], N)}  {bar}')
print(f'정확히 100.0인 관측: {sum(1 for c in cs if c == 100.0):,}건 · 99.5 이상: {sum(1 for c in cs if c >= 99.5):,}건')

# 상단과 나머지의 밀도 비교 — 균등한지, 한 구간이 튀는지
print('\n5점 구간 관측 (전 구간) — 계단·공백 확인')
five = collections.Counter(min(int(c // 5), 19) for c in cs)
for b in range(20):
    lo = b * 5
    bar = '█' * int(round(120 * five[b] / N))
    print(f'[{lo:3d},{lo+5:3d}{"]" if b == 19 else ")"} {five[b]:7,d} {pct(five[b], N)}  {bar}')

# 상단 이웃 구간 비율 — 90~100이 80~90 대비 몇 배인지 (몰림이면 >1, 꼬리면 <1)
r80 = sum(1 for c in cs if 80 <= c < 90); r90 = sum(1 for c in cs if c >= 90)
r70 = sum(1 for c in cs if 70 <= c < 80)
print(f'\n구간 비: [70,80) {r70:,} → [80,90) {r80:,} → [90,100] {r90:,}  '
      f'(90+/80대 = {r90/r80 if r80 else float("nan"):.2f}, 80대/70대 = {r80/r70 if r70 else float("nan"):.2f})')

# 장소별 창 안 최댓값 분포 — "역대 최대(100)"에 창 안에서 얼마나 닿는가
pmax = collections.defaultdict(float)
for r0, p, _, c in rows: pmax[(r0, p)] = max(pmax[(r0, p)], c)
mx = collections.Counter(min(int(v // 10), 9) for v in pmax.values())
print('\n관광지별 창 안 최댓값의 10구간 분포 (관광지 단위)')
for b in range(10):
    print(f'[{b*10:3d},{b*10+10:3d}{"]" if b == 9 else ")"} {mx[b]:5,d}곳 {pct(mx[b], len(pmax))}')
print(f'창 안 최댓값이 100.0인 관광지: {sum(1 for v in pmax.values() if v == 100.0):,}곳')

# ── 4. 제곱 변환의 배지 분포 ────────────────────────────────────────────
print('\n## 4. 제곱 변환 100 − c²/100 — 65/35 경계에서의 배지 분포')
print('경계가 집중률 척도로 옮겨 가는 자리: 선형 65→c=35, 35→c=65 / 제곱 65→c=59.2, 35→c=80.6')
def dist(fn, sub):
    cnt = collections.Counter(level(fn(c)) for c in sub)
    n = len(sub)
    return f'{100*cnt["한적"]/n:5.1f} / {100*cnt["보통"]/n:5.1f} / {100*cnt["붐빔"]/n:5.1f}'
print(f'{"지역":5s} {"선형 한적/보통/붐빔":>22s}   {"제곱 한적/보통/붐빔":>22s}   배지 바뀜')
for name in ['전체'] + regions_ok:
    sub = cs if name == '전체' else [c for r0, _, _, c in rows if r0 == name]
    changed = sum(1 for c in sub if level(q_linear(c)) != level(q_square(c)))
    print(f'{name:5s} {dist(q_linear, sub):>22s}   {dist(q_square, sub):>22s}   {pct(changed, len(sub))}')

print('\n제곱 변환에서 배지가 옮겨 가는 방향 (전체)')
move = collections.Counter((level(q_linear(c)), level(q_square(c))) for c in cs)
for (a, b), k in sorted(move.items(), key=lambda x: -x[1]):
    if a != b: print(f'  {a} → {b}: {k:,}건 ({100*k/N:.1f}%)')

# 한적도 척도에서의 분위수 비교
ql = sorted(q_linear(c) for c in cs); qq = sorted(q_square(c) for c in cs)
def qp(arr, p): return arr[min(N - 1, int(p * N))]
print('\n한적도 분위수     p10  p25  p50  p75  p90  평균')
print(f'  선형          {qp(ql,.1):4d} {qp(ql,.25):4d} {qp(ql,.5):4d} {qp(ql,.75):4d} {qp(ql,.9):4d}  {statistics.mean(ql):.1f}')
print(f'  제곱          {qp(qq,.1):4d} {qp(qq,.25):4d} {qp(qq,.5):4d} {qp(qq,.75):4d} {qp(qq,.9):4d}  {statistics.mean(qq):.1f}')

# 제곱이 실제로 상단 1점을 얼마나 무겁게 만드는지 — 구간별 한적도 낙차
print('\n집중률 10점이 한적도 몇 점인가 (선형은 항상 10)')
for lo in (0, 20, 40, 60, 80, 90):
    hi = lo + 10
    print(f'  집중률 {lo:3d}→{hi:3d}: 선형 {q_linear(lo)-q_linear(hi):3d}점 · 제곱 {q_square(lo)-q_square(hi):3d}점')
