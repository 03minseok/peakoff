# -*- coding: utf-8 -*-
"""기간 안 날짜 재배치의 제안 문턱 — "코스당 한두 개만 뜨는" 값을 분포에서 고른다.

⚠️ 검증용. 공사 추가 호출 없음 — measure.py와 같은 스냅샷(2026-09-15, 창 9/15~10/14)을 읽는다.

■ 숫자를 보기 전에 정한 규칙
  · 후보 문턱: 10, 15, 20, … (5 단위)
  · 고르기: 코스당 제안 개수 평균(옮기기·맞바꾸기 각각)이 **처음으로 2 이하**가 되는 문턱.
           그 값에서 평균이 1 미만이면 한 단계(5) 낮춘다. 결과를 보고 규칙을 바꾸지 않는다.
  · 제안 자격
      - 원래 자리가 한적(한적도 ≥ 65)이면 제안하지 않는다 (PLACE OFF·TIME OFF의 ALREADY_QUIET와 같은 자)
      - 옮기기: 대상 날의 칸 수 + 1 ≤ 상한. 상한 = max(코스에서 가장 많은 날의 칸 수, 5). 5는 설문 밀도 "알차게"의 하루 상한
      - 맞바꾸기: 두 칸 변화의 합(순개선) ≥ 문턱 AND 원래 자리 자체가 오른다(Δ원래 > 0).
                 상대 칸은 대상 날의 모든 칸 중 순개선이 가장 큰 것
      - 예측 창 밖 날짜는 대상이 아니다 (스냅샷은 창 안이라 여기서는 늘 안이다)
  · 코스: measure.py와 같다 — 지역 10곳 × 2박3일·3박4일 × 2,000개, 하루 3칸, 시드 고정
    ⚠️ 하루 3칸 고정이라 옮기기 상한(5)에 걸리는 일이 없다. 실제 코스는 4~5칸인 날이 있어 상한이 더 자주 걸린다
"""
import collections, datetime, glob, io, json, os, random, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
SNAP = os.path.join(HERE, '..', 'concentration-curve', 'snapshots')
SEED, TRIALS, SLOTS_PER_DAY, NIGHTS = 20260917, 2000, 3, (2, 3)
QUIET = 65
DAY_CAP_FLOOR = 5
THRESHOLDS = list(range(10, 65, 5))
HOLIDAY = {'20260924', '20260925', '20260926', '20260927', '20261003', '20261004', '20261005', '20261009'}


def quiet(c):
    return max(0, min(100, round(100 - c)))


def is_off(s):
    return s in HOLIDAY or datetime.date(int(s[:4]), int(s[4:6]), int(s[6:])).weekday() >= 5


regions = []
for path in sorted(glob.glob(os.path.join(SNAP, '*-2026-09-15.json'))):
    snap = json.load(io.open(path, encoding='utf-8'))
    if not snap['data']:
        continue
    dates = sorted({d for v in snap['data'].values() for d in v})
    full = {n: b for n, b in snap['data'].items() if all(d in b for d in dates)}
    regions.append((snap['meta']['name'], dates, full))

rng = random.Random(SEED)
courses = []      # dict(nights, off_trip, slots=[(day_idx, {day_idx: q})])
for name, dates, places in regions:
    names = sorted(places)
    for nights in NIGHTS:
        days = nights + 1
        need = days * SLOTS_PER_DAY
        for _ in range(TRIALS):
            start = rng.randrange(0, len(dates) - days + 1)
            trip = dates[start:start + days]
            picked = rng.sample(names, need)
            slots = []
            for i, p in enumerate(picked):
                slots.append((i // SLOTS_PER_DAY, [quiet(places[p][d]) for d in trip]))
            courses.append(dict(nights=nights, off_trip=any(is_off(d) for d in trip), slots=slots, days=days))


def proposals(c, t):
    """코스 하나에서 문턱 t로 뜨는 옮기기·맞바꾸기 제안 수, 그리고 각 제안의 크기."""
    slots, days = c['slots'], c['days']
    per_day = collections.Counter(d for d, _ in slots)
    cap = max(max(per_day.values()), DAY_CAP_FLOOR)
    moves, swaps = [], []
    for i, (di, qi) in enumerate(slots):
        cur = qi[di]
        if cur >= QUIET:
            continue
        # 옮기기
        best_move = max(((qi[e] - cur, e) for e in range(days) if e != di and per_day[e] + 1 <= cap), default=None)
        if best_move and best_move[0] >= t:
            moves.append(best_move[0])
        # 맞바꾸기
        best_swap = None
        for j, (dj, qj) in enumerate(slots):
            if dj == di:
                continue
            gain_i = qi[dj] - cur
            if gain_i <= 0:
                continue
            net = gain_i + (qj[di] - qj[dj])
            if best_swap is None or net > best_swap:
                best_swap = net
        if best_swap is not None and best_swap >= t:
            swaps.append(best_swap)
    return moves, swaps


print(f'코스 {len(courses):,}개 (2박3일 {sum(1 for c in courses if c["nights"] == 2):,} · 3박4일 {sum(1 for c in courses if c["nights"] == 3):,})')
print('제안 자격: 원래 자리 한적(≥65) 제외 · 옮기기 상한 max(최다 일차, 5) · 맞바꾸기는 두 칸 합 ≥ 문턱 & 원래 자리 상승\n')


def table(label, rows):
    print(f'■ {label} (코스 {len(rows):,}개)')
    print(f'  {"문턱":>4s} │ {"옮기기 코스당":>10s} {"코스 1개↑":>8s} │ {"맞바꾸기 코스당":>12s} {"코스 1개↑":>8s} │ {"둘 중 하나 코스당":>14s}')
    pick_m = pick_s = None
    for t in THRESHOLDS:
        pm, ps, pa = [], [], []
        for c in rows:
            m, s = proposals(c, t)
            pm.append(len(m)); ps.append(len(s)); pa.append(len(set(range(len(m))) | set(range(len(s)))) if False else max(len(m), len(s)))
        mm, ms = statistics.mean(pm), statistics.mean(ps)
        fm, fs = sum(1 for x in pm if x) / len(pm), sum(1 for x in ps if x) / len(ps)
        mark = ''
        if pick_m is None and mm <= 2:
            pick_m = t; mark += ' ←옮기기'
        if pick_s is None and ms <= 2:
            pick_s = t; mark += ' ←맞바꾸기'
        print(f'  {"+" + str(t):>4s} │ {mm:10.2f} {fm:8.1%} │ {ms:12.2f} {fs:8.1%} │ {statistics.mean(pa):14.2f}{mark}')
    print(f'  → 규칙대로 고른 문턱: 옮기기 +{pick_m} · 맞바꾸기 +{pick_s}\n')
    return pick_m, pick_s


all_pick = table('전체', courses)
table('2박 3일', [c for c in courses if c['nights'] == 2])
table('3박 4일', [c for c in courses if c['nights'] == 3])
table('주말·휴일 낀 코스', [c for c in courses if c['off_trip']])
table('평일만인 코스', [c for c in courses if not c['off_trip']])

# 고른 문턱에서 제안의 크기 분포와 맞바꾸기의 총점 효과
tm, ts = all_pick
print(f'■ 고른 문턱에서 제안의 모양 (옮기기 +{tm} · 맞바꾸기 +{ts})')
mv, sw, sw_total = [], [], []
for c in courses:
    m, s = proposals(c, min(tm, ts))
    mv += [x for x in m if x >= tm]
    sw += [x for x in s if x >= ts]
    sw_total += [x / len(c['slots']) for x in s if x >= ts]
q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(p * len(xs)))]
print(f'  옮기기 제안 {len(mv):,}건 · 개선폭 중앙 {statistics.median(mv):.0f} · p90 {q(mv, .9)}')
print(f'  맞바꾸기 제안 {len(sw):,}건 · 두 칸 합 중앙 {statistics.median(sw):.0f} · p90 {q(sw, .9)} · 코스 총점 변화 중앙 {statistics.median(sw_total):+.1f} · p90 {q(sw_total, .9):+.1f}')
both = sum(1 for c in courses if proposals(c, min(tm, ts))[0] and proposals(c, min(tm, ts))[1])
print(f'  옮기기·맞바꾸기가 같은 코스에 함께 뜨는 비율 {both / len(courses):.1%}')


# ─────────────────────────────────────────────────────────────────────────
# 방향별 — 제안을 "어느 날에서 어느 날로"로 갈라 센다 (2026-09-17 사용자 지적)
#
# 한 문턱을 쓰면 주말 낀 코스에만 뜨고 평일 코스에는 거의 안 뜬다. 주말→평일은 진폭이 커 어느 문턱이든
# 쉽게 넘고, 평일→평일은 진폭이 작아 같은 문턱을 못 넘는다. 그래서 방향마다 따로 "코스당 1~2개" 규칙을 적용해 본다.
#   · 방향 = (원래 날 종류 → 대상 날 종류), 종류 = 주말·휴일 / 평일
#   · ⚠️ 서버는 토·일만 안다(공휴일 표가 없다). 여기서는 공휴일도 주말로 쳤으니 서버 기준으로는
#     추석 목·금이 "평일"로 잡혀 평일 규칙이 적용된다 — 그 차이의 크기도 같이 센다
# ─────────────────────────────────────────────────────────────────────────
def moves_by_direction(c, t, holiday_as_off=True):
    slots, days, trip = c['slots'], c['days'], c['trip']
    per_day = collections.Counter(d for d, _ in slots)
    cap = max(max(per_day.values()), DAY_CAP_FLOOR)
    kind = lambda e: '주말' if (is_off(trip[e]) if holiday_as_off else datetime.date(int(trip[e][:4]), int(trip[e][4:6]), int(trip[e][6:])).weekday() >= 5) else '평일'
    out = collections.Counter()
    for di, qi in slots:
        cur = qi[di]
        if cur >= QUIET:
            continue
        best = max(((qi[e] - cur, e) for e in range(days) if e != di and per_day[e] + 1 <= cap), default=None)
        if best and best[0] >= t:
            out[(kind(di), kind(best[1]))] += 1
    return out


# 코스에 trip 날짜를 남기지 않았으므로 다시 만든다 (같은 시드 → 같은 코스)
rng = random.Random(SEED)
for c in courses:
    c['trip'] = None
idx = 0
for name, dates, places in regions:
    names = sorted(places)
    for nights in NIGHTS:
        days = nights + 1
        need = days * SLOTS_PER_DAY
        for _ in range(TRIALS):
            start = rng.randrange(0, len(dates) - days + 1)
            courses[idx]['trip'] = dates[start:start + days]
            rng.sample(names, need)
            idx += 1

DIRS = [('주말', '평일'), ('평일', '평일'), ('주말', '주말'), ('평일', '주말')]
print('\n■ 옮기기 제안을 방향으로 갈라 센 코스당 개수 (전체 40,000개 · 공휴일=주말)')
print(f'  {"문턱":>4s} │ ' + ' │ '.join(f'{a}→{b:2s}' for a, b in DIRS) + ' │  합계')
picked = {}
for t in THRESHOLDS:
    tot = collections.Counter()
    for c in courses:
        tot.update(moves_by_direction(c, t))
    row = [tot[d] / len(courses) for d in DIRS]
    print(f'  {"+" + str(t):>4s} │ ' + ' │ '.join(f'{x:8.2f}' for x in row) + f' │ {sum(row):6.2f}')

print('\n■ 방향별로 "코스당 1~2개" 규칙을 따로 적용하면 (그 방향의 제안이 생길 수 있는 코스만 분모)')
for a, b in DIRS:
    elig = [c for c in courses if any(
        (('주말' if is_off(c['trip'][e]) else '평일') == b) for e in range(c['days'])) and any(
        (('주말' if is_off(c['trip'][e]) else '평일') == a) for e in range(c['days']))]
    pick = None
    for t in THRESHOLDS:
        m = statistics.mean(moves_by_direction(c, t)[(a, b)] for c in elig) if elig else 0
        if pick is None and m <= 2:
            pick = (t, m)
    print(f'  {a}→{b}: 해당 코스 {len(elig):6,}개 · 규칙대로 고른 문턱 +{pick[0]} (코스당 {pick[1]:.2f}개)')

print('\n■ 서버 기준(토·일만 주말)으로 다시 세면 — 공휴일이 평일로 잡혀 생기는 차이 (+35 기준)')
a1 = collections.Counter(); a2 = collections.Counter()
for c in courses:
    a1.update(moves_by_direction(c, 35, True)); a2.update(moves_by_direction(c, 35, False))
for d in DIRS:
    print(f'  {d[0]}→{d[1]}: 공휴일=주말 {a1[d] / len(courses):.2f} · 토일만 {a2[d] / len(courses):.2f}')


# ─────────────────────────────────────────────────────────────────────────
# 안 B — 방향별 두 문턱을 실제로 걸면 코스 종류별로 몇 개가 뜨나 (옮기기·맞바꾸기 모두)
#   주말·휴일 → 평일 : T_WE   /   그 밖의 방향 : T_WD
#   맞바꾸기의 방향 = 원래 자리(카드가 붙는 칸)가 옮겨 가는 방향. 순개선 ≥ 그 방향 문턱.
#   서버 기준(토·일만 주말)으로 센다 — 실제 동작과 같게.
# ─────────────────────────────────────────────────────────────────────────
def sat_sun(s):
    return datetime.date(int(s[:4]), int(s[4:6]), int(s[6:])).weekday() >= 5


def proposals_b(c, t_we, t_wd):
    slots, days, trip = c['slots'], c['days'], c['trip']
    per_day = collections.Counter(d for d, _ in slots)
    cap = max(max(per_day.values()), DAY_CAP_FLOOR)
    thr = lambda a, b: t_we if (sat_sun(trip[a]) and not sat_sun(trip[b])) else t_wd
    moves = swaps = 0
    for i, (di, qi) in enumerate(slots):
        cur = qi[di]
        if cur >= QUIET:
            continue
        cand = [(qi[e] - cur, e) for e in range(days) if e != di and per_day[e] + 1 <= cap]
        if any(g >= thr(di, e) for g, e in cand):
            moves += 1
        ok = False
        for dj, qj in slots:
            if dj == di:
                continue
            gi = qi[dj] - cur
            if gi <= 0:
                continue
            if gi + (qj[di] - qj[dj]) >= thr(di, dj):
                ok = True
                break
        swaps += ok
    return moves, swaps


print('\n■ 안 B — 주말→평일 문턱 / 그 밖 문턱을 걸었을 때 코스당 개수 (서버 기준 토·일)')
groups = [('전체', courses), ('주말 낀', [c for c in courses if any(sat_sun(d) for d in c['trip'])]),
          ('평일만', [c for c in courses if not any(sat_sun(d) for d in c['trip'])]),
          ('2박3일', [c for c in courses if c['nights'] == 2]), ('3박4일', [c for c in courses if c['nights'] == 3])]
for t_we, t_wd in ((45, 10), (45, 15), (40, 10), (35, 35)):
    label = f'주말→평일 +{t_we} · 그 밖 +{t_wd}' if t_we != t_wd else f'단일 +{t_we} (안 A)'
    print(f'  {label}')
    for name, rows in groups:
        ms = [proposals_b(c, t_we, t_wd) for c in rows]
        m, s = statistics.mean(x[0] for x in ms), statistics.mean(x[1] for x in ms)
        fm = sum(1 for x in ms if x[0]) / len(ms); fs = sum(1 for x in ms if x[1]) / len(ms)
        print(f'    {name:6s} 옮기기 {m:4.2f}개 (코스 {fm:5.1%}) · 맞바꾸기 {s:4.2f}개 (코스 {fs:5.1%})')


# ─────────────────────────────────────────────────────────────────────────
# 맞바꾸기 — 원래 칸 자체에도 방향 문턱을 걸면 (2026-09-17 사용자 결정)
#   전: 원래 칸 변화 > 0 AND 합 ≥ 문턱
#   후: 원래 칸 변화 ≥ 문턱 AND 합 ≥ 문턱   (문턱 = 원래 칸이 옮겨 가는 방향의 값, 45/15)
# ─────────────────────────────────────────────────────────────────────────
def swaps_b(c, t_we, t_wd, origin_gate):
    slots, days, trip = c['slots'], c['days'], c['trip']
    thr = lambda a, b: t_we if (sat_sun(trip[a]) and not sat_sun(trip[b])) else t_wd
    n = 0; sizes = []
    for i, (di, qi) in enumerate(slots):
        cur = qi[di]
        if cur >= QUIET:
            continue
        best = None
        for dj, qj in slots:
            if dj == di:
                continue
            gi = qi[dj] - cur
            t = thr(di, dj)
            if gi <= 0 or (origin_gate and gi < t):
                continue
            net = gi + (qj[di] - qj[dj])
            if net >= t and (best is None or net > best[0]):
                best = (net, gi)
        if best:
            n += 1; sizes.append(best)
    return n, sizes


print('\n■ 맞바꾸기 — 원래 칸에도 방향 문턱을 걸면 (B2 = 45/15)')
for label, rows in groups:
    a = [swaps_b(c, 45, 15, False) for c in rows]
    b = [swaps_b(c, 45, 15, True) for c in rows]
    ga = [g for _, s in a for _, g in s]; gb = [g for _, s in b for _, g in s]
    print(f'  {label:6s} 코스당 {statistics.mean(x[0] for x in a):4.2f} → {statistics.mean(x[0] for x in b):4.2f}개 · '
          f'원래 칸 이득 중앙 {statistics.median(ga) if ga else 0:.0f} → {statistics.median(gb) if gb else 0:.0f} · '
          f'원래 칸 이득 15 미만인 제안 {sum(1 for g in ga if g < 15) / max(len(ga), 1):.1%} → {sum(1 for g in gb if g < 15) / max(len(gb), 1):.1%}')
