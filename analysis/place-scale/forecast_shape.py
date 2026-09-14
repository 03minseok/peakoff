# -*- coding: utf-8 -*-
"""집중률 30일 분포 형태 — 평탄형·뾰족형은 얼마나 되고, 서비스 판정에 어떻게 걸리나 (2026-09-15)

질문 (사용자·클로드웹): 집중률이 장소별 상대값이라
  (A) 체급 — 작은 곳의 "붐빔"이 실제로는 한산할 수 있다        → 검색량 등급으로 이미 일부 다룸(B2)
  (B) 형태 — 평소 늘 사람이 있다가 특정일에 튀는 곳은 평소가 낮게 나온다 → 검색량으로 안 풀림
  (B)가 실재하는지, 이미 받아 둔 30일 예측만으로 잰다. 순수 측정 — 서비스 코드 변경 없음.

자료: discovery-tmp 캐시(스냅샷 20260914_225219)의 장소별 한적도 30일 → 집중률 = 100 − 한적도. 20일 이상 있는 장소만.

형태 (주 정의 — 경계는 확정값이 아니다. 아래 민감도 표를 같이 본다)
  뾰족형  (최댓값 − 중앙값) ≥ 20 이고, 그 초과일(중앙값+20 이상)이 1~3일
  평탄형  뾰족형이 아니고 IQR(75−25 백분위) ≤ 10
  변동형  그 밖
  평탄형은 수준으로 한 번 더 나눈다: 30일 중앙값 기준 한적(≤35) · 보통 · 붐빔(>65)  ← CongestionLevel 경계 그대로

서비스에 걸리는 곳
  TIME OFF  30일 범위(최대−최소) < 5 → 그 장소 하나로는 날짜를 옮겨도 +5를 못 만든다
  PLACE OFF 지금 서비스(B2 켬) 붐빔 요청 × 40번 뽑기에서 원래 장소·추천 장소의 형태 비중
  체급      형태 × 검색량 등급(소·중·대·미상)

⚠️ 30일 창 안의 형태만 본다. 연중 최성수기가 창 밖이면 "평탄"은 비수기의 평탄일 수 있다 — 연중 형태가 아니다.
실행: python analysis/place-scale/forecast_shape.py
"""
import csv, datetime, io, json, os, pickle, random, statistics as st, sys, tempfile
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import search_rank_b2 as b2

OUT = os.path.join(HERE, 'b2-runs', 'shape-' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)
CACHE = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank', 'discovery-tmp')
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']
SIMS, LIMIT, POOL, BIAS, SEED = 40, 3, 3, 1.2, 20260914
MIN_DAYS = 20
SPIKE_T, SPIKE_MAX_DAYS, FLAT_IQR = 20, 3, 10
GNAME = {0: '미상', 1: '소형', 2: '중형', 3: '대형'}


def quantile(xs, p):
    s = sorted(xs); k = (len(s) - 1) * p; f = int(k); c = min(f + 1, len(s) - 1)
    return s[f] + (s[c] - s[f]) * (k - f)


def shape_of(series, spike_t=SPIKE_T, flat_iqr=FLAT_IQR, spike_max=SPIKE_MAX_DAYS):
    med = st.median(series); iqr = quantile(series, 0.75) - quantile(series, 0.25)
    spike_days = sum(v >= med + spike_t for v in series)
    if max(series) - med >= spike_t and 1 <= spike_days <= spike_max:
        return 'spiky'
    return 'flat' if iqr <= flat_iqr else 'varying'


def level_of(c):                                                                  # 집중률 → CongestionLevel (한적도 = 100 − c)
    q = 100 - c
    return 'QUIET' if q >= 65 else 'CROWDED' if q < 35 else 'MODERATE'


def pick(pool):
    top = sorted(pool, key=lambda x: -x[0])[:POOL]
    weights = [max(x[0], 1) ** BIAS for x in top]
    roll = random.random() * sum(weights)
    for x, w in zip(top, weights):
        roll -= w
        if roll <= 0: return x
    return top[-1]


def draw(rel, reg):
    drawn = []
    for pool in (rel, reg):
        if pool and len(drawn) < LIMIT: drawn.append(pick(pool))
    rest = [x for x in rel + reg if x not in drawn]
    while len(drawn) < LIMIT and rest:
        p = pick(rest); drawn.append(p); rest.remove(p)
    return drawn


place_rows, agg = [], defaultdict(Counter)
sens = Counter()
flat_level = Counter(); by_grade = defaultdict(Counter); timeoff_stuck = Counter()
origin_req = Counter(); cand_expo = Counter(); origin_req_total = cand_expo_total = 0
spiky_origin_on_spike = spiky_origin_total = 0
region_rows = []
for slug in SLUGS:
    I = pickle.load(open(os.path.join(CACHE, f'{slug}.pkl'), 'rb'))
    cat, grades, quiet = I['catalog'], I['grades'], I['quiet']
    shape, series_of = {}, {}
    for pid, days in quiet.items():
        if len(days) < MIN_DAYS: continue
        conc = [100 - v for _, v in sorted(days.items())]
        series_of[pid] = dict((d, 100 - v) for d, v in days.items())
        s = shape_of(conc); shape[pid] = s
        med = st.median(conc); iqr = quantile(conc, 0.75) - quantile(conc, 0.25); rng = max(conc) - min(conc)
        agg[slug][s] += 1; agg['_all'][s] += 1
        g = grades.get(pid, 0); by_grade[g][s] += 1
        if s == 'flat': flat_level[level_of(med)] += 1
        timeoff_stuck['stuck' if rng < 5 else 'ok'] += 1
        for t in (15, 20, 30):
            for w in (5, 10, 15):
                sens[(t, w, shape_of(conc, t, w))] += 1
        place_rows.append([I['label'], pid, cat[pid]['name'], f"{cat[pid]['c1']}/{cat[pid]['c2']}", GNAME[g], len(conc),
                           round(med, 1), round(st.mean(conc), 1), round(st.pstdev(conc), 2), round(iqr, 1), rng, max(conc),
                           sum(v >= med + SPIKE_T for v in conc), s, level_of(med)])
    # PLACE OFF — 지금 서비스(B2) 그대로 뽑아 원래 장소·추천 장소의 형태를 센다
    random.seed(SEED)
    reg_origin, reg_cand = Counter(), Counter()
    for o, d, oq, rel, reg in I['cells']:
        r2 = [x for x in rel if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        g2 = [x for x in reg if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        if not (r2 or g2) or o not in shape: continue
        reg_origin[shape[o]] += 1; origin_req[shape[o]] += 1; origin_req_total += 1
        if shape[o] == 'spiky':
            conc = list(series_of[o].values()); med = st.median(conc)
            spiky_origin_total += 1; spiky_origin_on_spike += series_of[o][d] >= med + SPIKE_T
        for _ in range(SIMS):
            for x in draw(r2, g2):
                if x[1] in shape:
                    reg_cand[shape[x[1]]] += 1; cand_expo[shape[x[1]]] += 1; cand_expo_total += 1
    n = sum(agg[slug].values())
    region_rows.append([I['label'], n] + [agg[slug][k] for k in ('flat', 'spiky', 'varying')]
                       + [round(100 * agg[slug][k] / n, 1) for k in ('flat', 'spiky', 'varying')]
                       + [reg_origin[k] for k in ('flat', 'spiky', 'varying')] + [reg_cand[k] for k in ('flat', 'spiky', 'varying')])
    print(f'{I["label"]:5s} 장소 {n:3d} · 평탄 {100*agg[slug]["flat"]/n:5.1f}% · 뾰족 {100*agg[slug]["spiky"]/n:5.1f}% · 변동 {100*agg[slug]["varying"]/n:5.1f}%'
          f' · 붐빔 요청의 원래 장소 평탄/뾰족/변동 {reg_origin["flat"]}/{reg_origin["spiky"]}/{reg_origin["varying"]}')

N = sum(agg['_all'].values())
print(f'\n[10개 지역 합 · 주 정의] 장소 {N} · 평탄 {agg["_all"]["flat"]} ({100*agg["_all"]["flat"]/N:.1f}%) · 뾰족 {agg["_all"]["spiky"]} ({100*agg["_all"]["spiky"]/N:.1f}%) · 변동 {agg["_all"]["varying"]} ({100*agg["_all"]["varying"]/N:.1f}%)')
fl = sum(flat_level.values())
print(f'  평탄형의 수준(30일 중앙값): 한적 {flat_level["QUIET"]} · 보통 {flat_level["MODERATE"]} · 붐빔 {flat_level["CROWDED"]}  (평탄형 {fl}곳)')
print('  체급별 (평탄 / 뾰족 / 변동):')
for g in (1, 2, 3, 0):
    t = sum(by_grade[g].values())
    if t: print(f'    {GNAME[g]} {t:3d}곳 · {100*by_grade[g]["flat"]/t:5.1f}% / {100*by_grade[g]["spiky"]/t:5.1f}% / {100*by_grade[g]["varying"]/t:5.1f}%')
print(f'  TIME OFF — 30일 범위 < 5 (그 장소 하나로는 날짜를 옮겨도 +5 불가): {timeoff_stuck["stuck"]}/{N} ({100*timeoff_stuck["stuck"]/N:.1f}%)')
print(f'  PLACE OFF 붐빔 요청의 원래 장소: 평탄 {100*origin_req["flat"]/origin_req_total:.1f}% · 뾰족 {100*origin_req["spiky"]/origin_req_total:.1f}% · 변동 {100*origin_req["varying"]/origin_req_total:.1f}% ({origin_req_total}건)')
print(f'    뾰족형 원래 장소 요청 중 그날이 튄 날(중앙값+{SPIKE_T} 이상)인 비율: {spiky_origin_on_spike}/{spiky_origin_total}')
print(f'  PLACE OFF 추천 노출의 형태: 평탄 {100*cand_expo["flat"]/cand_expo_total:.1f}% · 뾰족 {100*cand_expo["spiky"]/cand_expo_total:.1f}% · 변동 {100*cand_expo["varying"]/cand_expo_total:.1f}% ({cand_expo_total}회)')
print('\n[민감도] 뾰족 기준(최대−중앙 ≥ T, 1~3일) × 평탄 기준(IQR ≤ W) → 평탄 / 뾰족 / 변동 %')
for t in (15, 20, 30):
    print('  ' + ' · '.join(f'T{t} W{w}: {100*sens[(t,w,"flat")]/N:.0f}/{100*sens[(t,w,"spiky")]/N:.0f}/{100*sens[(t,w,"varying")]/N:.0f}' for w in (5, 10, 15)))

with io.open(os.path.join(OUT, 'places_shape.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['region', 'place_id', 'place_name', 'category', 'scale_grade', 'days', 'median_conc', 'mean_conc', 'std_conc', 'iqr_conc', 'range_conc', 'max_conc', 'spike_days', 'shape', 'median_level'])
    w.writerows(place_rows)
with io.open(os.path.join(OUT, 'regions_shape.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['region', 'places', 'flat', 'spiky', 'varying', 'flat_pct', 'spiky_pct', 'varying_pct', 'origin_req_flat', 'origin_req_spiky', 'origin_req_varying', 'cand_expo_flat', 'cand_expo_spiky', 'cand_expo_varying'])
    w.writerows(region_rows)
json.dump({'definition': {'spike_threshold': SPIKE_T, 'spike_max_days': SPIKE_MAX_DAYS, 'flat_iqr': FLAT_IQR, 'min_days': MIN_DAYS},
           'totals': dict(agg['_all']), 'flat_level': dict(flat_level), 'timeoff_stuck': dict(timeoff_stuck),
           'origin_requests': dict(origin_req), 'candidate_exposures': dict(cand_expo),
           'sensitivity': {f'T{t}_W{w}_{s}': v for (t, w, s), v in sens.items()}},
          io.open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'\n결과 -> {OUT}')
