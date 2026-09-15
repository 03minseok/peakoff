# -*- coding: utf-8 -*-
"""최성수기 수준 슬롯(집중률 ≥ 90)이 코스 총점(평균)에 묻히는 빈도.

⚠️ 검증용이다. measure.py가 남긴 snapshots/를 읽는다 — 추가 호출 없음.

선형 한적도의 대칭(99↔1)이 실제로 잘못된 답을 내는 자리는 평균이다.
코스 [99, 20]의 총점은 [60, 60]과 같은 40(보통)이다. 이것이 얼마나 자주 일어나는지 잰다.

코스는 region-candidates/next.py와 같은 모양 — 날짜 하나를 고르고 그날의 장소 6곳을 뽑는다
(사용자 코스는 하루에 놓이므로 요일 효과를 평균으로 뭉개지 않는다). 지역당 2,000개, 시드 고정.
"""
import collections, datetime, glob, io, json, os, random, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
SLOTS, TRIALS, SEED = 6, 2000, 20260915
PEAK = 90                       # "최성수기 수준" — 100 = 자기 최성수기라는 닻에서 바로 나오는 선
HOLIDAY = {'20260924', '20260925', '20260926', '20260927', '20261003', '20261004', '20261005', '20261009'}


def level(q): return '한적' if q >= 65 else ('보통' if q >= 35 else '붐빔')
def q_lin(c): return max(0, min(100, round(100 - c)))
def q_sq(c):  return max(0, min(100, round(100 - c * c / 100)))
def is_off(d):
    dt = datetime.date(int(d[:4]), int(d[4:6]), int(d[6:]))
    return d in HOLIDAY or dt.weekday() >= 5


rng = random.Random(SEED)
courses = []                    # (region, date, [c…])
for path in sorted(glob.glob(os.path.join(HERE, 'snapshots', '*.json'))):
    snap = json.load(io.open(path, encoding='utf-8'))
    name = snap['meta']['name']
    by_date = collections.defaultdict(list)
    for place, byday in snap['data'].items():
        for d, c in byday.items(): by_date[d].append(c)
    dates = [d for d, v in by_date.items() if len(v) >= SLOTS]
    if not dates: continue
    for _ in range(TRIALS):
        d = rng.choice(dates)
        courses.append((name, d, rng.sample(by_date[d], SLOTS)))


def summarize(label, rows):
    n = len(rows)
    if not n: return
    has = [r for r in rows if max(r[2]) >= PEAK]
    tot = collections.Counter(level(round(statistics.mean(q_lin(c) for c in r[2]))) for r in has)
    buried = tot['보통'] + tot['한적']
    # 제곱 척도를 65/35에 그대로 얹으면 그 코스들의 총점 배지는 어디로 가나 (경계 무효는 알고 보는 참고값)
    tot_sq = collections.Counter(level(round(statistics.mean(q_sq(c) for c in r[2]))) for r in has)
    print(f'{label:12s} 코스 {n:6,d} · 90+ 슬롯 있음 {len(has):5,d} ({100*len(has)/n:5.1f}%) '
          f'→ 총점 붐빔 {100*tot["붐빔"]/max(len(has),1):5.1f}% · 보통 {100*tot["보통"]/max(len(has),1):5.1f}% · 한적 {100*tot["한적"]/max(len(has),1):5.1f}% '
          f'| 묻힘 = 전체의 {100*buried/n:5.1f}%'
          f' | 제곱이면 붐빔 {100*tot_sq["붐빔"]/max(len(has),1):5.1f}% · 한적 {100*tot_sq["한적"]/max(len(has),1):5.1f}%')


print(f'무작위 {SLOTS}칸 코스 · 지역당 {TRIALS:,}개 · 최성수기 수준 = 집중률 ≥ {PEAK}\n')
print('"묻힘" = 90+ 슬롯이 하나 이상 있는데 코스 총점 배지가 보통 또는 한적인 코스\n')
summarize('전체', courses)
summarize('  평일', [r for r in courses if not is_off(r[1])])
summarize('  주말·공휴일', [r for r in courses if is_off(r[1])])
print()
for name in sorted({r[0] for r in courses}, key=lambda n: [r[0] for r in courses].index(n)):
    summarize(name, [r for r in courses if r[0] == name])

# 묻힌 코스의 속을 본다 — 90+ 슬롯이 몇 칸이고 나머지는 어떤 값인가
print('\n## 묻힌 코스의 속 (전체)')
buried = [r for r in courses if max(r[2]) >= PEAK
          and level(round(statistics.mean(q_lin(c) for c in r[2]))) != '붐빔']
k = collections.Counter(sum(1 for c in r[2] if c >= PEAK) for r in buried)
print('90+ 슬롯 칸 수:', ' · '.join(f'{i}칸 {100*k[i]/len(buried):.1f}%' for i in sorted(k)))
others = [c for r in buried for c in r[2] if c < PEAK]
print(f'나머지 슬롯의 집중률: 평균 {statistics.mean(others):.1f} · 중앙 {statistics.median(others):.1f}')
tot = [round(statistics.mean(q_lin(c) for c in r[2])) for r in buried]
print(f'묻힌 코스의 총점(선형 한적도): 평균 {statistics.mean(tot):.1f} · 최소 {min(tot)} · 최대 {max(tot)}')
print(f'묻힌 코스 중 총점이 보통 하한(35)에서 5점 안(35~39): {100*sum(1 for t in tot if t < 40)/len(tot):.1f}%')

# 문턱 민감도 — 95, 99
for peak in (95, 99):
    has = [r for r in courses if max(r[2]) >= peak]
    bur = sum(1 for r in has if level(round(statistics.mean(q_lin(c) for c in r[2]))) != '붐빔')
    print(f'\n최성수기 문턱을 {peak}로 두면: 해당 코스 {100*len(has)/len(courses):.1f}% · 그중 묻힘 {100*bur/max(len(has),1):.1f}% · 전체의 {100*bur/len(courses):.1f}%')

# 반대 방향도 잰다 — 붐빔 총점인데 90+ 슬롯이 하나도 없는 코스 (전부 60~80대라서 붐빔이 된 경우)
crowded = [r for r in courses if level(round(statistics.mean(q_lin(c) for c in r[2]))) == '붐빔']
no_peak = sum(1 for r in crowded if max(r[2]) < PEAK)
print(f'\n반대: 총점 붐빔 코스 {len(crowded):,}개 중 90+ 슬롯이 없는 코스 {no_peak:,}개 ({100*no_peak/max(len(crowded),1):.1f}%)')
