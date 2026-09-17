# -*- coding: utf-8 -*-
"""슬롯 단위 날짜 재배치의 효과 — 여행 기간 안에서 장소 하나만 다른 날로 옮기면 한적도가 얼마나 오르나.

⚠️ 검증용이다. 서비스는 이 파일을 읽지 않는다. 공사 추가 호출 없음 —
   analysis/concentration-curve/snapshots/(2026-09-15 수집, 예측 창 9/15~10/14)만 읽는다.

■ 무엇과 다른가
TIME OFF는 코스 전체를 앞뒤로 민다(여행 날짜가 바뀐다). 여기서 재는 것은 여행 날짜는 그대로 두고
"3박 4일 안에 불국사는 가고 싶다"처럼 그 장소 하나만 기간 안의 다른 날로 보내는 경우다.

■ 코스를 어떻게 만드나 (숫자를 보기 전에 정했다)
  · 지역: 스냅샷에 자료가 있는 10곳(여수는 응답 0건이라 빠진다)
  · 기간: 2박 3일 · 3박 4일, 시작일은 창 안에서 균등 무작위(끝날이 창을 넘지 않게)
  · 하루 3칸(설문 일정 밀도 "적당"의 하한) — 2박 3일 9칸, 3박 4일 12칸
  · 장소는 그 지역 예측 대상에서 겹치지 않게 무작위로 뽑는다(서비스 설문 초안도 한 여행에 같은 곳을 두 번 넣지 않는다)
  · 지역 × 기간마다 코스 2,000개, 시드 고정
  · 한적도 = round(100 − 집중률), 0~100으로 자른다(Quietness.of와 같은 식)

■ 무엇을 재나
  슬롯 하나(장소 p, 방문일 d)의 개선폭 = max{ 한적도(p, e) : e는 같은 여행의 다른 날 } − 한적도(p, d)
  음수면 "지금 날이 기간 안에서 가장 한적하다"는 뜻이라 개선폭 0으로 센다(옮길 이유가 없다).
  문턱은 "이상"으로 센다(서비스의 +5 하한과 같은 방향).

■ 판단 기준 (사용자가 미리 정함)
  · 개선폭 10점 이상인 슬롯이 코스당 거의 없으면 → 만들 이유가 없다
  · 자주 생기면 → 문턱을 어디에 둘지 이 분포에서 정한다
  "거의 없다"가 숫자로 정해지지 않아, 결과를 보기 전에 이렇게 읽기로 적어 둔다(해석은 사용자가 바꿀 수 있다):
    → 개선폭 10점 이상 슬롯을 하나라도 가진 코스가 전체의 10% 미만이면 "거의 없다"
  결과를 보고 이 선을 옮기지 않는다.

■ 재지 않은 것
  · 동선 — 스냅샷에 좌표가 없다. 옮긴 날에 그 장소가 다른 칸들과 멀어질 수 있다
  · 그날 여는지·예약 — 자료가 없다
  · 창에 추석(9/24~27)·개천절(10/3~5)·한글날(10/9)이 들어 있다. 다른 달이면 결과가 다를 수 있다(재지 않음)
"""
import collections, datetime, glob, io, json, os, random, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SNAP = os.path.join(ROOT, 'analysis/concentration-curve/snapshots')

SEED = 20260917
TRIALS = 2000
SLOTS_PER_DAY = 3
NIGHTS = (2, 3)
THRESHOLDS = (5, 10, 15, 20)
RARE_COURSE_SHARE = 0.10          # "거의 없다"의 읽기 — 결과를 보기 전에 정했다
HOLIDAY = {'20260924', '20260925', '20260926', '20260927', '20261003', '20261004', '20261005', '20261009'}
WD = '월화수목금토일'


def quiet(c):
    return max(0, min(100, round(100 - c)))


def to_date(s):
    return datetime.date(int(s[:4]), int(s[4:6]), int(s[6:]))


def is_off(s):
    return s in HOLIDAY or to_date(s).weekday() >= 5


def pct(n, d):
    return f'{100 * n / d:5.1f}%' if d else '    -'


def quantiles(values):
    v = sorted(values)
    n = len(v)
    at = lambda p: v[min(n - 1, int(p * n))]
    return f'p25 {at(.25):>3} · 중앙 {statistics.median(v):>4} · p75 {at(.75):>3} · p90 {at(.90):>3} · p95 {at(.95):>3} · 최대 {v[-1]:>3}'


# ── 수집 ─────────────────────────────────────────────────────────────────
regions = []
for path in sorted(glob.glob(os.path.join(SNAP, '*-2026-09-15.json'))):
    snap = json.load(io.open(path, encoding='utf-8'))
    data = snap['data']
    if not data:
        continue
    dates = sorted({d for v in data.values() for d in v})
    full = {name: byday for name, byday in data.items() if all(d in byday for d in dates)}
    regions.append((snap['meta']['name'], dates, full))

print(f'스냅샷 2026-09-15 · 창 {regions[0][1][0]}~{regions[0][1][-1]} ({len(regions[0][1])}일) · 지역 {len(regions)}곳')
print(f'코스: 지역 × 기간(2박3일·3박4일)마다 {TRIALS:,}개 · 하루 {SLOTS_PER_DAY}칸 · 시드 {SEED}\n')

rng = random.Random(SEED)
slots = []     # dict(region, nights, off_trip, course_id, gain, cur_off, best_off)
courses = []   # dict(region, nights, off_trip, gains=[...])
cid = 0
for name, dates, places in regions:
    names = sorted(places)
    for nights in NIGHTS:
        days = nights + 1
        need = days * SLOTS_PER_DAY
        if len(names) < need:
            print(f'  {name} {nights}박: 장소 {len(names)}곳 < {need}칸이라 건너뜀')
            continue
        for _ in range(TRIALS):
            start = rng.randrange(0, len(dates) - days + 1)
            trip = dates[start:start + days]
            off_trip = any(is_off(d) for d in trip)
            picked = rng.sample(names, need)
            gains = []
            qs = []            # 칸마다 (방문일, {날짜: 한적도})
            for i, place in enumerate(picked):
                d = trip[i // SLOTS_PER_DAY]
                qs.append((d, {e: quiet(places[place][e]) for e in trip}))
                cur = quiet(places[place][d])
                others = [(quiet(places[place][e]), e) for e in trip if e != d]
                best, best_day = max(others)
                gain = max(0, best - cur)
                gains.append(gain)
                slots.append(dict(region=name, nights=nights, off_trip=off_trip, course=cid, gain=gain,
                                  cur_off=is_off(d), best_off=is_off(best_day), raw=best - cur))
            courses.append(dict(region=name, nights=nights, off_trip=off_trip, gains=gains, qs=qs))
            cid += 1


def report(label, slot_rows, course_rows):
    if not slot_rows:
        return
    g = [s['gain'] for s in slot_rows]
    n = len(g)
    print(f'■ {label}  (코스 {len(course_rows):,}개 · 슬롯 {n:,}칸)')
    print(f'  1. 슬롯당 최대 개선폭: {quantiles(g)}')
    print(f'     지금 날이 이미 기간 중 가장 한적(개선 0): {pct(sum(1 for x in g if x == 0), n)}')
    print('  2. 슬롯 비율    ' + ' · '.join(f'{t}점↑ {pct(sum(1 for x in g if x >= t), n)}' for t in THRESHOLDS))
    m = len(course_rows)
    print('  3. 코스 비율    ' + ' · '.join(
        f'{t}점↑ {pct(sum(1 for c in course_rows if any(x >= t for x in c["gains"])), m)}' for t in THRESHOLDS))
    print('     코스당 개수  ' + ' · '.join(
        f'{t}점↑ {statistics.mean(sum(1 for x in c["gains"] if x >= t) for c in course_rows):4.2f}칸' for t in THRESHOLDS))
    print()


print('=' * 100)
report('전체', slots, courses)

print('=' * 100)
print('4. 주말·휴일이 낀 코스 vs 평일만인 코스  (주말·휴일 = 토·일 + 9/24~27 · 10/3~5 · 10/9)\n')
for flag, label in ((True, '주말·휴일 낀 코스'), (False, '평일만인 코스')):
    report(label, [s for s in slots if s['off_trip'] == flag], [c for c in courses if c['off_trip'] == flag])

print('=' * 100)
print('5. 기간 길이별\n')
for nights in NIGHTS:
    report(f'{nights}박 {nights + 1}일', [s for s in slots if s['nights'] == nights], [c for c in courses if c['nights'] == nights])

print('=' * 100)
print('참고 A. 기간 × 주말 교차 — 코스 비율(10점↑ 슬롯이 하나라도)\n')
for nights in NIGHTS:
    for flag, label in ((True, '주말·휴일 낀'), (False, '평일만')):
        rows = [c for c in courses if c['nights'] == nights and c['off_trip'] == flag]
        if rows:
            k = sum(1 for c in rows if any(x >= 10 for x in c['gains']))
            print(f'  {nights}박 {nights + 1}일 · {label:7s} 코스 {len(rows):6,}개 → {pct(k, len(rows))}')
print()

print('참고 B. 10점↑ 슬롯은 어떤 날에서 어떤 날로 옮기나\n')
big = [s for s in slots if s['gain'] >= 10]
if big:
    moves = collections.Counter((('주말·휴일' if s['cur_off'] else '평일'), ('주말·휴일' if s['best_off'] else '평일')) for s in big)
    for (a, b), k in moves.most_common():
        print(f'  {a:6s} → {b:6s} {k:7,d}칸 {pct(k, len(big))}')
print()

print('참고 C. 지역별 — 10점↑ 슬롯이 하나라도 있는 코스 비율 · 슬롯 비율\n')
for name, *_ in regions:
    rows = [c for c in courses if c['region'] == name]
    srows = [s for s in slots if s['region'] == name]
    if rows:
        k = sum(1 for c in rows if any(x >= 10 for x in c['gains']))
        ks = sum(1 for s in srows if s['gain'] >= 10)
        print(f'  {name:5s} 코스 {pct(k, len(rows))} · 슬롯 {pct(ks, len(srows))}')
print()

print('=' * 100)
print('참고 D. 하루 칸 수를 유지하면 — 두 칸의 날짜를 맞바꾼다\n')
print('  위 1~5는 칸마다 따로 가장 좋은 날을 고른 값이라, 여러 칸이 같은 평일로 몰려 하루 칸 수가 무너진다.')
print('  여기서는 다른 날의 두 칸을 맞바꿔 하루 칸 수를 지킨다. 순개선 = 옮긴 칸의 이득 + 맞바꾼 칸의 이득(손해는 음수).')
print('  코스마다 순개선이 가장 큰 맞바꾸기 하나를 본다. (판단 기준은 위 1~3이다 — 이 표로 판정을 바꾸지 않는다)\n')


def best_swap(c):
    best = 0
    qs = c['qs']
    for i in range(len(qs)):
        di, qi = qs[i]
        for j in range(i + 1, len(qs)):
            dj, qj = qs[j]
            if di == dj:
                continue
            net = (qi[dj] - qi[di]) + (qj[di] - qj[dj])
            best = max(best, net)
    return best


def swap_report(label, rows):
    if not rows:
        return
    b = [best_swap(c) for c in rows]
    m = len(rows)
    print(f'  {label:18s} 코스 {m:6,}개 · 최선 맞바꾸기 순개선 {quantiles(b)}')
    print('  ' + ' ' * 18 + '  코스 비율 ' + ' · '.join(f'{t}점↑ {pct(sum(1 for x in b if x >= t), m)}' for t in THRESHOLDS))
    # 코스 총점(칸 평균)으로 옮기면 얼마나 오르나 — 순개선을 칸 수로 나눈다
    avg = [round(x / len(c['qs']), 1) for x, c in zip(b, rows)]
    print('  ' + ' ' * 18 + f'  코스 총점 변화(순개선 ÷ 칸 수) 중앙 {statistics.median(avg)} · p90 {sorted(avg)[int(.9 * len(avg))]}')


swap_report('전체', courses)
for flag, label in ((True, '주말·휴일 낀 코스'), (False, '평일만인 코스')):
    swap_report(label, [c for c in courses if c['off_trip'] == flag])
for nights in NIGHTS:
    swap_report(f'{nights}박 {nights + 1}일', [c for c in courses if c['nights'] == nights])
print()

print('=' * 100)
share10 = sum(1 for c in courses if any(x >= 10 for x in c['gains'])) / len(courses)
print(f'판단 (미리 적은 읽기: 10점↑ 슬롯을 가진 코스 < {RARE_COURSE_SHARE:.0%} 이면 "거의 없다")')
print(f'  10점↑ 슬롯이 하나라도 있는 코스: {share10:.1%} → ' +
      ('"거의 없다" — 만들 이유가 없다' if share10 < RARE_COURSE_SHARE else '"자주 생긴다" — 문턱은 위 분포에서 정한다'))
