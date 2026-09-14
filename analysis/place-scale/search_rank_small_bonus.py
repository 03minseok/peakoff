# -*- coding: utf-8 -*-
"""검색량 낮을수록 추천도 가점 — 오버투어리즘 효과가 더 좋은가 (10개 지역, B2 관문 켠 채)

질문 (사용자 2026-09-15): "검색량 낮을수록 추천도를 올렸을 때 오버투어리즘 효과가 더 좋은지 확인해 달라."

안 (한적도:근접도 = 7:3 비율은 유지하고, 규모 항목 w를 떼어 준다)
  BASE  70 : 30                     지금
  P10   63 : 27 : 10  소규모(연속)   지역 안 검색량 역순위 0~100 (가장 적은 곳 100) · 미상 50
  P20   56 : 24 : 20
  P30   49 : 21 : 30
  P40   42 : 18 : 40
  P20U  P20과 같되 미상은 규모 항목 없이 70:30
  G10   63 : 27 : 10  소규모(등급)   (결과를 본 뒤 추가한 안 — 기준은 그대로)
  G20   56 : 24 : 20  소규모(등급)   소 100 · 중 50 · 대 0 · 미상 50  <- 서비스 등급표(등급만 있음)로 바로 만들 수 있는 안

효과 지표
  E1 절대 붐빔 대리값 감소율  1 - Σ(후보 검색량 × 후보 집중률) / Σ(원래 검색량 × 원래 집중률)   (둘 다 검색량 확인된 노출만)
     ⚠️ 가정: 검색량 ∝ 규모. 점수와 같은 자료(검색량)를 쓰므로 이 지표는 가점 쪽에 유리하게 기운다 — 아래 Q·R로 견제한다.
  E2 "덜 붐빌 곳으로 보낸" 비율  후보 대리값 < 원래 대리값인 노출의 비율
  Q  공사 예측만으로 본 품질    추천된 곳 평균 한적도 · 그날 여전히 붐빔(<35)인 곳으로 보낸 비율
  R  2차 쏠림                   최대 1곳 노출 비중 · 상위 10곳 비중 · 과부하 장소 수(노출 비중 ÷ 검색량 비중 ≥ 5, 노출 비중 ≥ 1%)
  F  분산 규칙                  1위 고정률(첫 자리 풀 3+) · 고유 장소 · 평균 거리

사전 판단 기준 (실행 전에 정함 — 바꾸지 않는다). 모두 BASE 대비
  C1 효과     E1이 +3.0%p 이상 좋아지고, 10개 지역 중 8곳 이상에서 좋아진다
  C2 한적도   평균 한적도 하락 ≤ 1.0점 · 붐빔 착지 비율 상승 ≤ 1.0%p
  C3 2차 쏠림 최대 1곳 비중 상승 ≤ 1.0%p (지역 최대) · 상위 10곳 비중 상승 ≤ 2.0%p (합) · 과부하 장소 수가 늘지 않는다
  C4 분산     1위 고정률 상승 ≤ 2.0%p (지역 최대) · 고유 장소 감소 ≤ 5%
  C5 거리     평균 거리 증가 ≤ 0.5km

⚠️ 검색건수는 방문 수가 아니다. 스냅샷만 쓴다(공사·서버 호출 없음). 서비스 코드는 건드리지 않는다.
실행: python analysis/place-scale/search_rank_small_bonus.py
"""
import contextlib, csv, datetime, io, json, os, pickle, random, statistics as st, sys, tempfile
from collections import Counter

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import search_rank_b2 as b2

SNAP = os.path.join(HERE, 'b2-runs', '20260914_225219')
OUT = os.path.join(HERE, 'b2-runs', 'small-bonus-' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)
TMP = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank', 'small-bonus-tmp'); os.makedirs(os.path.join(TMP, 'snapshots'), exist_ok=True)
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']
SIMS, LIMIT, POOL, BIAS = 40, 3, 3, 1.2
SEEDS = [20260914, 7]
VARIANTS = {'BASE': ('none', 0, ''), 'P10': ('pct', 10, 'neutral'), 'P20': ('pct', 20, 'neutral'), 'P30': ('pct', 30, 'neutral'),
            'P40': ('pct', 40, 'neutral'), 'P20U': ('pct', 20, 'skip'), 'G10': ('grade', 10, 'neutral'), 'G20': ('grade', 20, 'neutral')}


def smallness_table(search):
    items = sorted(search.items(), key=lambda kv: kv[1]); n = len(items); out = {}; i = 0
    while i < n:
        j = i
        while j + 1 < n and items[j + 1][1] == items[i][1]: j += 1
        for k in range(i, j + 1): out[items[k][0]] = round(100 * (1 - ((i + j) / 2) / (n - 1))) if n > 1 else 50
        i = j + 1
    return out


def prox(d): return b2.half_up(max(0.0, min(100.0, 100.0 - d * b2.PENALTY_PER_KM)))


def score(variant, c, qc, dd, grades, small):
    kind, w, unk = VARIANTS[variant]
    base = b2.half_up((qc * 70 + prox(dd) * 30) / 100)
    if kind == 'none' or (unk == 'skip' and not grades.get(c)): return base
    s = small.get(c, 50) if kind == 'pct' else {1: 100, 2: 50, 3: 0}.get(grades.get(c, 0), 50)
    wq = round(70 * (100 - w) / 100); wp = 100 - w - wq
    return b2.half_up((qc * wq + prox(dd) * wp + s * w) / 100)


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


def load_region(slug):
    cache = os.path.join(TMP, f'{slug}.pkl')
    if os.path.exists(cache): return pickle.load(open(cache, 'rb'))
    S, _ = b2.load_or_fetch(slug, SNAP, os.path.join(TMP, 'snapshots'), datetime.date.today())
    with contextlib.redirect_stdout(io.StringIO()):
        R = b2.analyze(slug, S, b2.find_csv(b2.REGIONS[slug][0]), TMP, SIMS)
    I = {k: R['_internals'][k] for k in ('cells', 'catalog', 'grades', 'search')}; I['label'] = R['label']
    pickle.dump(I, open(cache, 'wb'))
    return I


def run(variant, I, seed):
    random.seed(seed)
    grades, search, small = I['grades'], I['search'], I['small']
    expo = Counter(); qs, dists, crowded = [], [], 0
    abs_o = abs_c = 0.0; covered = better = total = 0; fixed3 = []
    for o, d, oq, rel, reg in I['cells']:
        def keep(xs):
            return [(score(variant, c, qc, dd, grades, small), c, qc, dd) for s, c, qc, dd in xs
                    if not (grades.get(o, 0) == 1 and grades.get(c, 0) == 3)]       # ScaleGate.blocks (B2)
        r2, g2 = keep(rel), keep(reg)
        if not (r2 or g2): continue
        firsts = Counter()
        for _ in range(SIMS):
            drawn = draw(r2, g2); firsts[drawn[0][1]] += 1
            for s, c, qc, dd in drawn:
                total += 1; expo[c] += 1; qs.append(qc); dists.append(dd); crowded += qc < b2.CROWDED_BELOW
                if o in search and c in search:
                    ao, ac = search[o] * (100 - oq), search[c] * (100 - qc)
                    covered += 1; abs_o += ao; abs_c += ac; better += ac < ao
        if len(r2 or g2) >= POOL: fixed3.append(max(firsts.values()) / SIMS)
    tot_search = sum(search.values())
    overload = [c for c, v in expo.items() if c in search and v / total >= 0.01 and (v / total) / (search[c] / tot_search) >= 5]
    return {'exposures': total, 'E1': 1 - abs_c / abs_o if abs_o else None, 'E2': better / covered if covered else None, 'coverage': covered / total,
            'quiet': st.mean(qs), 'crowded': crowded / total, 'dist': st.mean(dists), 'distinct': len(expo),
            'max_share': max(expo.values()) / total, 'top10': sum(v for _, v in expo.most_common(10)) / total,
            'overload': len(overload),
            'overload_names': [(I['catalog'][c]['name'], round(100 * expo[c] / total, 1), search[c]) for c in sorted(overload, key=lambda c: -expo[c])[:5]],
            'fixed3': st.mean(fixed3) if fixed3 else 0,
            'small_share': sum(v for c, v in expo.items() if grades.get(c) == 1) / total}


regions = {}
for slug in SLUGS:
    I = load_region(slug); I['small'] = smallness_table(I['search']); regions[slug] = I

res = {s: {v: {} for v in VARIANTS} for s in SEEDS}
rows = []
for seed in SEEDS:
    for slug, I in regions.items():
        for v in VARIANTS:
            m = run(v, I, seed); res[seed][v][slug] = m
            if seed == SEEDS[0]:
                rows.append([I['label'], v] + [m[k] for k in ('exposures', 'coverage', 'E1', 'E2', 'quiet', 'crowded', 'dist', 'distinct', 'max_share', 'top10',
                                                              'overload', 'fixed3', 'small_share')]
                            + ['; '.join(f'{n}({p}%, 검색 {s})' for n, p, s in m['overload_names'])])

with io.open(os.path.join(OUT, 'variants_by_region.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['region', 'variant', 'exposures', 'abs_proxy_coverage', 'E1_abs_proxy_reduction', 'E2_share_sent_less_crowded', 'mean_quietness', 'crowded_landing',
                'mean_distance_km', 'distinct', 'max_place_share', 'top10_share', 'overload_places', 'fixed_first_pool3', 'small_share', 'overload_top'])
    w.writerows(rows)


def agg(seed, v):
    R = res[seed][v]; n = {s: R[s]['exposures'] for s in R}; N = sum(n.values())
    wmean = lambda k: sum(R[s][k] * n[s] for s in R) / N
    return {'E1': wmean('E1'), 'E2': wmean('E2'), 'quiet': wmean('quiet'), 'crowded': wmean('crowded'), 'dist': wmean('dist'),
            'distinct': sum(R[s]['distinct'] for s in R), 'top10': wmean('top10'), 'overload': sum(R[s]['overload'] for s in R),
            'small_share': wmean('small_share'), 'coverage': wmean('coverage')}


seed = SEEDS[0]; A = {v: agg(seed, v) for v in VARIANTS}; B = A['BASE']
print('사전 기준: C1 E1 +3.0%p & 8/10 지역 · C2 한적도 -1.0 이내 & 붐빔 착지 +1.0%p 이내 · C3 최대 1곳 +1.0%p · 상위10 +2.0%p · 과부하 수 증가 없음 · C4 고정률 +2.0%p · 고유 -5% · C5 거리 +0.5km')
print(f'E1 대리값이 계산되는 노출 비중(둘 다 검색량 확인): {100 * B["coverage"]:.1f}%\n')
summary = {}
for v in VARIANTS:
    a = A[v]
    per_region_better = sum(res[seed][v][s]['E1'] > res[seed]['BASE'][s]['E1'] for s in SLUGS)
    max_share_rise = max(res[seed][v][s]['max_share'] - res[seed]['BASE'][s]['max_share'] for s in SLUGS)
    fixed_rise = max(res[seed][v][s]['fixed3'] - res[seed]['BASE'][s]['fixed3'] for s in SLUGS)
    j = {'C1': a['E1'] - B['E1'] >= 0.03 and per_region_better >= 8,
         'C2': B['quiet'] - a['quiet'] <= 1.0 and a['crowded'] - B['crowded'] <= 0.01,
         'C3': max_share_rise <= 0.01 and a['top10'] - B['top10'] <= 0.02 and a['overload'] <= B['overload'],
         'C4': fixed_rise <= 0.02 and (B['distinct'] - a['distinct']) / B['distinct'] <= 0.05,
         'C5': a['dist'] - B['dist'] <= 0.5}
    seed2 = agg(SEEDS[1], v)
    summary[v] = {**a, 'E1_better_regions': per_region_better, 'max_share_rise_region_max': max_share_rise, 'fixed3_rise_region_max': fixed_rise,
                  'judge': j, 'seed2_E1': seed2['E1'], 'seed2_quiet': seed2['quiet']}
    print(f'{v:5s} E1 {100*a["E1"]:5.1f}% (Δ{100*(a["E1"]-B["E1"]):+.1f}p, 지역 {per_region_better}/10) · E2 {100*a["E2"]:.1f}% · 한적도 {a["quiet"]:.2f} (Δ{a["quiet"]-B["quiet"]:+.2f}) '
          f'· 붐빔착지 {100*a["crowded"]:.2f}% (Δ{100*(a["crowded"]-B["crowded"]):+.2f}p) · 소형 {100*a["small_share"]:.1f}% · 최대1곳 Δ{100*max_share_rise:+.1f}p '
          f'· 상위10 {100*a["top10"]:.1f}% · 과부하 {a["overload"]} · 고정률 Δ{100*fixed_rise:+.1f}p · 고유 {a["distinct"]} · 거리 {a["dist"]:.2f} '
          f'· 판정 {"".join("O" if j[k] else "X" for k in j)} · seed2 E1 {100*seed2["E1"]:.1f}%')
print('\n지역별 E1 (BASE -> P20 -> G20) · 한적도 · 과부하 (BASE -> P20)')
for s in SLUGS:
    r = {v: res[seed][v][s] for v in VARIANTS}
    print(f'  {regions[s]["label"]:5s} E1 {100*r["BASE"]["E1"]:5.1f} -> {100*r["P20"]["E1"]:5.1f} -> {100*r["G20"]["E1"]:5.1f} · 한적도 {r["BASE"]["quiet"]:.1f} -> {r["P20"]["quiet"]:.1f} '
          f'· 최대1곳 {100*r["BASE"]["max_share"]:.1f} -> {100*r["P20"]["max_share"]:.1f}% · 과부하 {r["BASE"]["overload"]} -> {r["P20"]["overload"]} {r["P20"]["overload_names"][:3]}')
json.dump({'seeds': SEEDS, 'sims': SIMS, 'snapshot': SNAP, 'variants': VARIANTS, 'summary': summary},
          io.open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
print(f'\n결과 -> {OUT}')
