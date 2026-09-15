# -*- coding: utf-8 -*-
"""BASE / P10 / P10U 재현 — 분석가 회신(2026-09-15)의 추가 검증 요청

안
  BASE  0.70H + 0.30P
  P10   0.63H + 0.27P + 0.10D      D = 지역 안 검색량 역순위 백분위(가장 적은 곳 100) · 미상 D=50   (8절과 같음)
  P10U  검색량 확인: 0.63H + 0.27P + 0.10D  /  검색량 미상: 0.70H + 0.30P
        미상 D=50은 중립이 아니다 — S_미상 − S_BASE = 5 − 0.1·S_BASE (기존 점수 50 미만이면 가점, 초과면 감점)

이름 (분석가 회신에 따라 바꾼다)
  E1  → "검색수요 보정 집중부하 감소율"   1 − Σ(후보 검색량×후보 집중률)/Σ(원래 검색량×원래 집중률). 절대 방문객 감소율이 아니다.
        점수와 같은 검색량으로 재므로 순환 측정이다 — 보조 지표로만 읽는다.
  과부하 장소 → "검색수요 대비 노출 불균형 경보 장소"   노출 비중 ≥ 1% AND 노출 비중 ÷ 지역 검색량 비중 ≥ 5

검색량과 무관한 지표 (추가)
  HHI           Σ 노출비중²  (지역별)
  선택률        장소 i의 노출 횟수 ÷ (장소 i가 적격 후보로 등장한 요청 수 × 40)
  노출 증감      장소별 P10·P10U − BASE

판정
  C1~C5는 8절 사전 기준 그대로 판정한다.
  HHI·선택률에는 사전에 정한 경계가 없다 — 수치만 보고하고 통과/탈락을 매기지 않는다(경계는 분석가와 정한다).

⚠️ 검색건수는 방문 수가 아니다. 스냅샷만 쓴다(공사·서버 호출 없음). 서비스 코드는 건드리지 않는다.
실행: python analysis/place-scale/search_rank_p10u.py   (먼저 search_rank_small_bonus.py가 한 번 돌아 지역 캐시가 있어야 한다)
"""
import csv, datetime, io, json, os, pickle, random, statistics as st, sys, tempfile
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import search_rank_b2 as b2

OUT = os.path.join(HERE, 'b2-runs', 'p10u-' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)
CACHE = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank', 'small-bonus-tmp')
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']
SIMS, LIMIT, POOL, BIAS = 40, 3, 3, 1.2
SEEDS = [20260914, 7, 11]
VARIANTS = ['BASE', 'P10', 'P10U']
AUDIT_NAMES = ['영랑호 설화공원', '미륵암(남원)', '태안 안면도 모감주나무 군락']
GNAME = {0: '미상', 1: '소형', 2: '중형', 3: '대형'}


def smallness_table(search):
    items = sorted(search.items(), key=lambda kv: kv[1]); n = len(items); out = {}; i = 0
    while i < n:
        j = i
        while j + 1 < n and items[j + 1][1] == items[i][1]: j += 1
        for k in range(i, j + 1): out[items[k][0]] = round(100 * (1 - ((i + j) / 2) / (n - 1))) if n > 1 else 50
        i = j + 1
    return out


def prox(d): return b2.half_up(max(0.0, min(100.0, 100.0 - d * b2.PENALTY_PER_KM)))


def score(variant, c, qc, dd, small):
    if variant == 'BASE' or (variant == 'P10U' and c not in small):
        return b2.half_up((qc * 70 + prox(dd) * 30) / 100)
    return b2.half_up((qc * 63 + prox(dd) * 27 + small.get(c, 50) * 10) / 100)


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


def run(variant, I, seed):
    random.seed(seed)
    grades, search, small = I['grades'], I['search'], I['small']
    expo, appear, pool_sizes = Counter(), Counter(), defaultdict(list)
    trans = Counter(); qs, dists, crowded = [], [], 0
    abs_o = abs_c = 0.0; covered = better = total = 0; fixed3 = []
    for o, d, oq, rel, reg in I['cells']:
        def keep(xs):
            return [(score(variant, c, qc, dd, small), c, qc, dd) for s, c, qc, dd in xs
                    if not (grades.get(o, 0) == 1 and grades.get(c, 0) == 3)]       # ScaleGate.blocks (B2)
        r2, g2 = keep(rel), keep(reg)
        avail = r2 + g2
        for x in avail: appear[x[1]] += 1; pool_sizes[x[1]].append(len(avail))
        if not avail: continue
        firsts = Counter()
        for _ in range(SIMS):
            drawn = draw(r2, g2); firsts[drawn[0][1]] += 1
            for s, c, qc, dd in drawn:
                total += 1; expo[c] += 1; qs.append(qc); dists.append(dd); crowded += qc < b2.CROWDED_BELOW
                trans[(grades.get(o, 0), grades.get(c, 0))] += 1
                if o in search and c in search:
                    ao, ac = search[o] * (100 - oq), search[c] * (100 - qc)
                    covered += 1; abs_o += ao; abs_c += ac; better += ac < ao
        if len(r2 or g2) >= POOL: fixed3.append(max(firsts.values()) / SIMS)
    tot_search = sum(search.values())
    load = {c: (v / total) / (search[c] / tot_search) for c, v in expo.items() if c in search}
    alerts = {c for c, v in expo.items() if c in search and v / total >= 0.01 and load[c] >= 5}
    rate = {c: expo[c] / (appear[c] * SIMS) for c in appear}
    rates_sorted = sorted(rate.values(), reverse=True)
    top5 = rates_sorted[:max(1, round(len(rates_sorted) * 0.05))]
    return {'exposures': total, 'E1': 1 - abs_c / abs_o if abs_o else None, 'E2': better / covered if covered else None,
            'quiet': st.mean(qs), 'crowded': crowded / total, 'dist': st.mean(dists), 'distinct': len(expo),
            'max_share': max(expo.values()) / total, 'top10': sum(v for _, v in expo.most_common(10)) / total,
            'hhi': sum((v / total) ** 2 for v in expo.values()), 'alerts': alerts, 'fixed3': st.mean(fixed3) if fixed3 else 0,
            'unknown_share': sum(v for c, v in expo.items() if not grades.get(c)) / total,
            'rate': rate, 'max_rate': rates_sorted[0], 'top5_rate': st.mean(top5), 'appear': appear, 'expo': expo, 'load': load,
            'pool_mean': {c: st.mean(v) for c, v in pool_sizes.items()}, 'trans': trans}


regions = {}
for slug in SLUGS:
    I = pickle.load(open(os.path.join(CACHE, f'{slug}.pkl'), 'rb')); I['small'] = smallness_table(I['search']); regions[slug] = I

R = {seed: {v: {s: run(v, regions[s], seed) for s in SLUGS} for v in VARIANTS} for seed in SEEDS}
S0 = SEEDS[0]


def agg(seed, v):
    X = R[seed][v]; n = {s: X[s]['exposures'] for s in SLUGS}; N = sum(n.values())
    wm = lambda k: sum(X[s][k] * n[s] for s in SLUGS) / N
    return {k: wm(k) for k in ('E1', 'E2', 'quiet', 'crowded', 'dist', 'top10', 'hhi', 'unknown_share')} | {
        'distinct': sum(X[s]['distinct'] for s in SLUGS), 'alerts': sum(len(X[s]['alerts']) for s in SLUGS),
        'max_share_region_max': max(X[s]['max_share'] for s in SLUGS), 'fixed3_region_max': max(X[s]['fixed3'] for s in SLUGS)}


# ── 1. 요약 · 사전 기준 C1~C5 ─────────────────────────────────────────
A = {v: agg(S0, v) for v in VARIANTS}; B = A['BASE']
summary = {}
print('[10개 지역 합 · seed 20260914]   E1 = 검색수요 보정 집중부하 감소율(보조) · 경보 = 검색수요 대비 노출 불균형 경보 장소')
for v in VARIANTS:
    a = A[v]
    better_regions = sum(R[S0][v][s]['E1'] > R[S0]['BASE'][s]['E1'] for s in SLUGS)
    ms_rise = max(R[S0][v][s]['max_share'] - R[S0]['BASE'][s]['max_share'] for s in SLUGS)
    fx_rise = max(R[S0][v][s]['fixed3'] - R[S0]['BASE'][s]['fixed3'] for s in SLUGS)
    j = {} if v == 'BASE' else {
        'C1': a['E1'] - B['E1'] >= 0.03 and better_regions >= 8,
        'C2': B['quiet'] - a['quiet'] <= 1.0 and a['crowded'] - B['crowded'] <= 0.01,
        'C3': ms_rise <= 0.01 and a['top10'] - B['top10'] <= 0.02 and a['alerts'] <= B['alerts'],
        'C4': fx_rise <= 0.02 and (B['distinct'] - a['distinct']) / B['distinct'] <= 0.05,
        'C5': a['dist'] - B['dist'] <= 0.5}
    seeds_e1 = [agg(s, v)['E1'] for s in SEEDS]; seeds_alerts = [agg(s, v)['alerts'] for s in SEEDS]; seeds_hhi = [agg(s, v)['hhi'] for s in SEEDS]
    summary[v] = a | {'E1_better_regions': better_regions, 'max_share_rise_region_max': ms_rise, 'fixed3_rise_region_max': fx_rise, 'judge': j,
                      'seed_E1': seeds_e1, 'seed_alerts': seeds_alerts, 'seed_hhi': seeds_hhi}
    print(f'  {v:5s} E1 {100*a["E1"]:.1f}% (지역 {better_regions}/10) · E2 {100*a["E2"]:.1f}% · 한적도 {a["quiet"]:.2f} · 붐빔착지 {100*a["crowded"]:.2f}% · 최대1곳 상승 {100*ms_rise:+.1f}p '
          f'· 상위10 {100*a["top10"]:.1f}% · HHI {a["hhi"]:.4f} · 고유 {a["distinct"]} · 거리 {a["dist"]:.2f} · 경보 {a["alerts"]} · 미상 노출 {100*a["unknown_share"]:.1f}% '
          f'· 고정률 상승 {100*fx_rise:+.1f}p · 판정 {"".join(k + ("O" if j[k] else "X") + " " for k in j) or "-"}')
    print(f'        seed별 E1 {[round(100*x, 2) for x in seeds_e1]} · 경보 {seeds_alerts} · HHI {[round(x, 4) for x in seeds_hhi]}')

# ── 2. 지역별 ───────────────────────────────────────────────────────────
region_rows = []
print('\n[지역별] HHI · 최대 선택률 · 선택률 상위 5% 평균 · 경보 · E1 · 한적도   (BASE / P10 / P10U)')
for s in SLUGS:
    x = {v: R[S0][v][s] for v in VARIANTS}
    for seed in SEEDS:
        for v in VARIANTS:
            m = R[seed][v][s]
            region_rows.append([regions[s]['label'], seed, v, m['exposures'], m['E1'], m['E2'], m['quiet'], m['crowded'], m['max_share'], m['top10'], m['hhi'],
                                m['distinct'], m['dist'], len(m['alerts']), m['max_rate'], m['top5_rate'], m['unknown_share'], m['fixed3']])
    mark = '  ← 후보 풀 작은 지역' if s in ('gapyeong', 'namwon') else ''
    print(f'  {regions[s]["label"]:5s} HHI {" / ".join(f"{x[v]["hhi"]:.4f}" for v in VARIANTS)} · 최대선택률 {" / ".join(f"{100*x[v]["max_rate"]:.0f}%" for v in VARIANTS)} '
          f'· 상위5% {" / ".join(f"{100*x[v]["top5_rate"]:.1f}%" for v in VARIANTS)} · 경보 {" / ".join(str(len(x[v]["alerts"])) for v in VARIANTS)} '
          f'· E1 {" / ".join(f"{100*x[v]["E1"]:.1f}" for v in VARIANTS)} · 한적도 {" / ".join(f"{x[v]["quiet"]:.1f}" for v in VARIANTS)}{mark}')
with io.open(os.path.join(OUT, 'regions.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['region', 'seed', 'variant', 'exposures', 'E1_search_demand_adjusted_load_reduction', 'E2', 'mean_quietness', 'crowded_landing', 'max_place_share', 'top10_share',
                'hhi', 'distinct', 'mean_distance_km', 'imbalance_alert_places', 'max_selection_rate', 'top5pct_selection_rate_mean', 'unknown_exposure_share', 'fixed_first_pool3'])
    w.writerows(region_rows)

# ── 3. 선택률 변화 · 장소별 노출 증감 ───────────────────────────────────
place_rows = []; rise = {v: Counter() for v in ('P10', 'P10U')}
for s in SLUGS:
    I = regions[s]; tot_search = sum(I['search'].values()); x = {v: R[S0][v][s] for v in VARIANTS}
    for c in sorted(set(x['BASE']['appear']) | set(x['P10']['expo']) | set(x['P10U']['expo'])):
        rb = x['BASE']['rate'].get(c, 0)
        for v in ('P10', 'P10U'):
            rv = x[v]['rate'].get(c, 0)
            if rb > 0 and rv >= 1.5 * rb: rise[v]['x1.5'] += 1
            if rb > 0 and rv >= 2.0 * rb: rise[v]['x2'] += 1
        place_rows.append([I['label'], c, I['catalog'][c]['name'], GNAME[I['grades'].get(c, 0)], I['search'].get(c, ''),
                           round(I['search'][c] / tot_search, 5) if c in I['search'] else '', x['BASE']['appear'].get(c, 0), round(x['BASE']['pool_mean'].get(c, 0), 1),
                           *[x[v]['expo'].get(c, 0) for v in VARIANTS], x['P10']['expo'].get(c, 0) - x['BASE']['expo'].get(c, 0), x['P10U']['expo'].get(c, 0) - x['BASE']['expo'].get(c, 0),
                           *[round(x[v]['rate'].get(c, 0), 4) for v in VARIANTS], *[round(x[v]['load'][c], 2) if c in x[v]['load'] else '' for v in VARIANTS],
                           *[c in x[v]['alerts'] for v in VARIANTS]])
with io.open(os.path.join(OUT, 'places.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['region', 'place_id', 'place_name', 'scale_grade', 'search_count', 'search_share', 'eligible_appearances', 'mean_candidate_pool_when_eligible',
                'expo_BASE', 'expo_P10', 'expo_P10U', 'delta_P10', 'delta_P10U', 'rate_BASE', 'rate_P10', 'rate_P10U',
                'load_BASE', 'load_P10', 'load_P10U', 'alert_BASE', 'alert_P10', 'alert_P10U'])
    w.writerows(place_rows)
print(f'\n[선택률] BASE 대비 1.5배↑ 장소 P10 {rise["P10"]["x1.5"]} · P10U {rise["P10U"]["x1.5"]}  /  2배↑ P10 {rise["P10"]["x2"]} · P10U {rise["P10U"]["x2"]}   (배수 경계는 판정이 아니라 분포 설명용)')

# ── 4. 규모 등급 전환표 ────────────────────────────────────────────────
trans_rows = []
print('\n[규모 전환] 원래 등급 → 추천 등급 노출 비중 (원래 등급별 행 합 100%)   BASE / P10 / P10U')
for og in (3, 2, 1, 0):
    cells = []
    for cg in (1, 2, 3, 0):
        vals = []
        for v in VARIANTS:
            t = Counter(); [t.update(R[S0][v][s]['trans']) for s in SLUGS]
            row_total = sum(t[(og, g)] for g in (0, 1, 2, 3))
            vals.append(t[(og, cg)] / row_total if row_total else 0)
            trans_rows.append([GNAME[og], GNAME[cg], v, t[(og, cg)], vals[-1]])
        cells.append(f'{GNAME[cg]} {"/".join(f"{100*x:.1f}" for x in vals)}')
    print(f'  {GNAME[og]} → ' + ' · '.join(cells))
with io.open(os.path.join(OUT, 'grade_transitions.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['origin_grade', 'candidate_grade', 'variant', 'exposures', 'row_share']); w.writerows(trans_rows)

# ── 5. 경보 감사 ──────────────────────────────────────────────────────
audit_rows = []
print('\n[경보 감사] 지정 3곳 + P10에서 새로 경보에 든 곳 · 경보에서 빠진 곳')
for s in SLUGS:
    I = regions[s]; x = {v: R[S0][v][s] for v in VARIANTS}; tot_search = sum(I['search'].values())
    named = {c for c, p in I['catalog'].items() if p['name'] in AUDIT_NAMES}
    new_p10 = x['P10']['alerts'] - x['BASE']['alerts']; gone_p10 = x['BASE']['alerts'] - x['P10']['alerts']
    new_p10u = x['P10U']['alerts'] - x['BASE']['alerts']
    for c in sorted(named | new_p10 | gone_p10 | new_p10u, key=lambda c: -x['P10']['expo'].get(c, 0)):
        stable = all(c in R[seed]['P10'][s]['alerts'] for seed in SEEDS)
        why = ('지정' if c in named else '') + (' P10 신규' if c in new_p10 else '') + (' P10 제외' if c in gone_p10 else '') + (' P10U 신규' if c in new_p10u else '')
        structural = c in x['BASE']['alerts']
        row = [I['label'], c, I['catalog'][c]['name'], why.strip(), I['search'].get(c, ''), round(I['search'][c] / tot_search, 5) if c in I['search'] else '',
               x['BASE']['appear'].get(c, 0), round(x['BASE']['pool_mean'].get(c, 0), 1), *[x[v]['expo'].get(c, 0) for v in VARIANTS],
               *[round(x[v]['rate'].get(c, 0), 4) for v in VARIANTS], *[round(x[v]['load'][c], 1) if c in x[v]['load'] else '' for v in VARIANTS],
               structural, stable]
        audit_rows.append(row)
        print(f'  {I["label"]:5s} {I["catalog"][c]["name"][:18]:18s} [{why.strip()}] 검색 {row[4]} · 등장 {row[6]} (풀 평균 {row[7]}) · 노출 {row[8]}/{row[9]}/{row[10]} '
              f'· 선택률 {100*row[11]:.1f}/{100*row[12]:.1f}/{100*row[13]:.1f}% · 부하배수 {row[14]}/{row[15]}/{row[16]} · 가점 없이도 경보 {structural} · seed 3개 모두 P10 경보 {stable}')
with io.open(os.path.join(OUT, 'alert_audit.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['region', 'place_id', 'place_name', 'reason', 'search_count', 'search_share', 'eligible_appearances', 'mean_candidate_pool_when_eligible',
                'expo_BASE', 'expo_P10', 'expo_P10U', 'rate_BASE', 'rate_P10', 'rate_P10U', 'load_BASE', 'load_P10', 'load_P10U',
                'alert_in_BASE_structural', 'P10_alert_all_seeds'])
    w.writerows(audit_rows)

json.dump({'seeds': SEEDS, 'sims': SIMS, 'source_cache': 'small-bonus-tmp (snapshot 20260914_225219)', 'variants': VARIANTS,
           'selection_rate_rise_counts': {v: dict(rise[v]) for v in rise}, 'summary': summary},
          io.open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
print(f'\n결과 -> {OUT}')
