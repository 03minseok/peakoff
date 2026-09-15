# -*- coding: utf-8 -*-
"""추천도에 "규모(검색량)" 항목을 넣을지 — 전제 확인과 안 비교. 10개 지역, B2 관문이 켜진 지금 서비스가 기준.

질문 (사용자 제안 2026-09-14)
  "검색량이 많을수록 규모가 큰 관광지라 가정하고, 체급 높은 곳에서 한산한 곳으로 보낼 가능성을 열자.
   지금은 체급 자체가 작아서 원래 사람이 적게 가는 관광지는 선택받지 못한다."

1부 · 전제 확인 — 작은 곳은 정말 덜 뽑히나, 덜 뽑힌다면 어느 단계에서 떨어지나
  규모 등급별로 (붐빔 요청의 후보 자리에서) 닿는 후보 → 그날 자료 → +5 통과 → 뽑힘을 센다.
  점수는 +5를 통과한 후보들 사이의 순서만 바꾼다. +5에서 떨어지는 곳은 점수로 구하지 못한다.

2부 · 안 비교 (관문 B2는 모두 켠 채, 뽑기 규칙 WeightedPicker Pool 3 · 1.2 그대로)
  BASE    지금: 한적도 70 · 근접도 30
  L20     한적도 56 · 근접도 24 · 대규모 20   (검색량 많을수록 가점 — 제안을 글자 그대로 읽은 안)
  S10     한적도 63 · 근접도 27 · 소규모 10   (소규모 = 지역 안 검색량 역순위 0~100, 미상 50)
  S20     한적도 56 · 근접도 24 · 소규모 20   (미상 50)
  S20U    S20과 같되 미상은 규모 항목 없이 70:30
  S20REL  한적도 56 · 근접도 24 · 규모 차 20  (후보가 원래 장소보다 작으면 100 · 같거나 미상 50 · 크면 0)
  SLOT    점수는 70:30 그대로, 뽑힌 3곳에 소형이 없고 자격 있는 소형이 있으면 마지막 자리를 소형 풀에서 가중 뽑기로 채움

⚠️ 검색건수는 방문 수가 아니다. 점수 실험도 등급·순위만 쓴다.
⚠️ 스냅샷 재사용: 공사·서버를 부르지 않는다.
실행: python analysis/place-scale/search_rank_scale_score.py [스냅샷 실행 폴더]
"""
import csv, datetime, io, json, math, os, random, statistics as st, sys, tempfile
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import search_rank_b2 as b2

SNAP = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'b2-runs', '20260914_225219')
OUT = os.path.join(HERE, 'b2-runs', 'scale-score-' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)
TMP = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank', 'scale-score-tmp'); os.makedirs(os.path.join(TMP, 'snapshots'), exist_ok=True)
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']
SIMS, LIMIT, POOL, BIAS, SEED = 40, 3, 3, 1.2, 20260914
VARIANTS = ['BASE', 'L20', 'S10', 'S20', 'S20U', 'S20REL', 'SLOT']
WEIGHTS = {'BASE': (70, 30, 0), 'L20': (56, 24, 20), 'S10': (63, 27, 10), 'S20': (56, 24, 20), 'S20U': (56, 24, 20), 'S20REL': (56, 24, 20), 'SLOT': (70, 30, 0)}
GNAME = {0: '미상', 1: '소형', 2: '중형', 3: '대형'}

def prox(d): return b2.half_up(max(0.0, min(100.0, 100.0 - d * b2.PENALTY_PER_KM)))

def smallness_table(search):
    """지역 안 검색량 역순위 0~100 (가장 적은 곳 100). 동률은 평균 순위."""
    if not search: return {}
    items = sorted(search.items(), key=lambda kv: kv[1])            # 적은 것부터
    n = len(items); out = {}; i = 0
    while i < n:
        j = i
        while j + 1 < n and items[j + 1][1] == items[i][1]: j += 1
        avg = (i + j) / 2
        for k in range(i, j + 1): out[items[k][0]] = round(100 * (1 - avg / (n - 1))) if n > 1 else 50
        i = j + 1
    return out

def score_for(variant, o, x, grades, small):
    base, c, qc, dd = x
    wq, wp, ws = WEIGHTS[variant]
    if ws == 0: return base
    if variant == 'S20U' and not grades.get(c): return base
    if variant == 'S20REL':
        go, gc = grades.get(o, 0), grades.get(c, 0)
        s = 50 if not go or not gc or go == gc else (100 if gc < go else 0)
    elif variant == 'L20':
        s = 100 - small.get(c, 50)                                                  # 검색량 많을수록 가점 (제안을 글자 그대로 읽은 안)
    else:
        s = small.get(c, 50)
    return b2.half_up((qc * wq + prox(dd) * wp + s * ws) / 100)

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

def run_variant(variant, I):
    random.seed(SEED)
    grades, small, catalog = I['grades'], I['small'], I['catalog']
    expo = Counter(); pair = Counter(); qs, gains, dists, bases = [], [], [], []
    fixed3 = []; top3_changed = 0; by_origin = defaultdict(Counter)
    for o, d, oq, rel, reg in I['cells']:
        blocked = lambda c: grades.get(o, 0) == 1 and grades.get(c, 0) == 3          # ScaleGate.blocks (B2)
        rel2 = [x for x in rel if not blocked(x[1])]; reg2 = [x for x in reg if not blocked(x[1])]
        # 점수만 바꾼다. 튜플 첫 칸을 새 점수로, 나머지(원래 70:30 점수 포함)는 따로 들고 간다
        remap = lambda xs: [(score_for(variant, o, x, grades, small), x[1], x[2], x[3], x[0]) for x in xs]
        r2, g2 = remap(rel2), remap(reg2)
        avail = r2 + g2
        if not avail: continue
        base_top = {x[1] for x in sorted([(x[4],) + x[1:] for x in avail], key=lambda x: -x[0])[:LIMIT]}
        var_top = {x[1] for x in sorted(avail, key=lambda x: -x[0])[:LIMIT]}
        top3_changed += base_top != var_top
        firsts = Counter()
        small_pool = [x for x in avail if grades.get(x[1]) == 1]
        for _ in range(SIMS):
            drawn = draw(r2, g2)
            if variant == 'SLOT' and small_pool and not any(grades.get(x[1]) == 1 for x in drawn) and len(avail) > LIMIT:
                candidates = [x for x in small_pool if x not in drawn[:-1]]
                if candidates: drawn[-1] = pick(candidates)
            firsts[drawn[0][1]] += 1
            for s, c, qc, dd, base in drawn:
                expo[c] += 1; pair[(o, c)] += 1; qs.append(qc); gains.append(qc - oq); dists.append(dd); bases.append(base)
                by_origin[grades.get(o, 0)][grades.get(c, 0)] += 1
        if len(r2 or g2) >= POOL: fixed3.append(max(firsts.values()) / SIMS)
    total = sum(expo.values())
    both = [(o, c, v) for (o, c), v in pair.items() if grades.get(o) and grades.get(c)]
    nb = sum(v for *_, v in both)
    small_expo = {c: v for c, v in expo.items() if grades.get(c) == 1}
    return {
        'exposures': total,
        'share_by_grade': {GNAME[g]: sum(v for c, v in expo.items() if grades.get(c, 0) == g) / total for g in (1, 2, 3, 0)},
        'large_origin_to_small': by_origin[3][1] / sum(by_origin[3].values()) if by_origin[3] else None,
        'medium_origin_to_small': by_origin[2][1] / sum(by_origin[2].values()) if by_origin[2] else None,
        'down_move_share': sum(v for o, c, v in both if grades[c] < grades[o]) / nb if nb else None,
        'up_move_share': sum(v for o, c, v in both if grades[c] > grades[o]) / nb if nb else None,
        'mean_quietness': st.mean(qs), 'mean_gain': st.mean(gains), 'mean_distance': st.mean(dists), 'mean_base_score': st.mean(bases),
        'distinct': len(expo), 'distinct_small': len(small_expo),
        'top10_share': sum(v for _, v in expo.most_common(10)) / total,
        'max_place_share': max(expo.values()) / total,
        'max_small_place_share': max(small_expo.values()) / total if small_expo else 0,
        'fixed_first_pool3': st.mean(fixed3) if fixed3 else None,
        'top3_changed': top3_changed / len(I['cells']),
        'expo': expo,
    }

def premise(I):
    """규모 등급별 후보 깔때기: 닿음(분류·15km) → 그날 자료 → +5 → (관문) → 노출."""
    grades, quiet = I['grades'], I['quiet']
    reach = Counter(); data = Counter(); gain = Counter(); qual = Counter(); q_on_data = defaultdict(list)
    for o, d, oq, rel, reg in I['cells']:
        R, G = I['rel_static'][o], I['reg_static'][o]
        ids = {c: dd for c, dd in R['reach']}; ids.update({c: dd for c, dd in G['reach'] if c not in ids})
        for c, dd in ids.items():
            g = grades.get(c, 0); reach[g] += 1
            if d in quiet[c]:
                data[g] += 1; q_on_data[g].append(quiet[c][d])
                if quiet[c][d] - oq >= b2.MIN_GAIN: gain[g] += 1
        for x in rel + reg:
            if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3): qual[grades.get(x[1], 0)] += 1
    place_q = defaultdict(list)
    for p in I['linked']:
        if quiet[p]: place_q[grades.get(p, 0)].append(st.mean(quiet[p].values()))
    return {'places': Counter(grades.get(p, 0) for p in I['linked']), 'reach': reach, 'data': data, 'gain': gain, 'qual': qual,
            'mean_q_candidate_day': {g: st.mean(v) for g, v in q_on_data.items()}, 'mean_q_place_30d': {g: st.mean(v) for g, v in place_q.items()}}

# ── 실행 ───────────────────────────────────────────────────────────────
today = datetime.date.today()
ALL = {v: defaultdict(float) for v in VARIANTS}
PREMISE = defaultdict(Counter); PQ = defaultdict(list); PQD = defaultdict(list)
rows_variant, rows_premise = [], []
for slug in SLUGS:
    label = b2.REGIONS[slug][0]
    found = b2.find_csv(label)
    S, _ = b2.load_or_fetch(slug, SNAP, os.path.join(TMP, 'snapshots'), today)
    R = b2.analyze(slug, S, found, TMP, SIMS)
    I = R['_internals']; I['small'] = smallness_table(I['search'])
    P = premise(I)
    exposA = run_variant('BASE', I)
    for g in (1, 2, 3, 0):
        rows_premise.append([label, GNAME[g], P['places'][g], P['reach'][g], P['data'][g], P['gain'][g], P['qual'][g], exposA['expo'] and sum(v for c, v in exposA['expo'].items() if I['grades'].get(c, 0) == g),
                             round(P['mean_q_candidate_day'].get(g, float('nan')), 1), round(P['mean_q_place_30d'].get(g, float('nan')), 1)])
        for k in ('places', 'reach', 'data', 'gain', 'qual'): PREMISE[k][g] += P[k][g]
    print(f'\n[{label}] 1부 전제 — 등급별 (장소 · 닿은 후보자리 · 그날자료 · +5통과 · 관문후 자격 · 노출)')
    for g in (1, 2, 3, 0):
        ex = sum(v for c, v in exposA['expo'].items() if I['grades'].get(c, 0) == g)
        print(f'   {GNAME[g]}: {P["places"][g]:>3} · {P["reach"][g]:>6} · {P["data"][g]:>6} ({100*P["data"][g]/max(P["reach"][g],1):.0f}%) · {P["gain"][g]:>6} ({100*P["gain"][g]/max(P["data"][g],1):.0f}%) · {P["qual"][g]:>6} · 노출 {ex:>6} (자격 1건당 {ex/max(P["qual"][g],1)/SIMS:.2f}) '
              f'· 후보일 평균 한적도 {P["mean_q_candidate_day"].get(g, float("nan")):.1f} · 장소 30일 평균 {P["mean_q_place_30d"].get(g, float("nan")):.1f}')
    print(f'[{label}] 2부 안 비교')
    for v in VARIANTS:
        M = exposA if v == 'BASE' else run_variant(v, I)
        sh = M['share_by_grade']
        print(f'   {v:6s} 노출비중 소{100*sh["소형"]:.1f}/중{100*sh["중형"]:.1f}/대{100*sh["대형"]:.1f}/미상{100*sh["미상"]:.1f} · 대형→소형 {100*(M["large_origin_to_small"] or 0):.1f}% · 중형→소형 {100*(M["medium_origin_to_small"] or 0):.1f}% '
              f'· 하향 {100*(M["down_move_share"] or 0):.1f}% · 상향 {100*(M["up_move_share"] or 0):.1f}% · 한적도 {M["mean_quietness"]:.1f} (개선 {M["mean_gain"]:.1f}) · 거리 {M["mean_distance"]:.2f} · 70:30점수 {M["mean_base_score"]:.1f} '
              f'· 고유 {M["distinct"]} (소형 {M["distinct_small"]}) · 상위10 {100*M["top10_share"]:.1f}% · 최대1곳 {100*M["max_place_share"]:.1f}% (소형 최대 {100*M["max_small_place_share"]:.1f}%) · 고정 {100*(M["fixed_first_pool3"] or 0):.1f}% · 상위3 변경 {100*M["top3_changed"]:.1f}%')
        rows_variant.append([label, v, M['exposures'], sh['소형'], sh['중형'], sh['대형'], sh['미상'], M['large_origin_to_small'], M['medium_origin_to_small'], M['down_move_share'], M['up_move_share'],
                             M['mean_quietness'], M['mean_gain'], M['mean_distance'], M['mean_base_score'], M['distinct'], M['distinct_small'], M['top10_share'], M['max_place_share'],
                             M['max_small_place_share'], M['fixed_first_pool3'], M['top3_changed']])
        A = ALL[v]; n = M['exposures']
        A['exposures'] += n
        for k in ('mean_quietness', 'mean_gain', 'mean_distance', 'mean_base_score'): A[k] += M[k] * n
        for g in ('소형', '중형', '대형', '미상'): A['sh_' + g] += sh[g] * n
        A['distinct'] += M['distinct']; A['distinct_small'] += M['distinct_small']
        A['fixed'] = max(A['fixed'], M['fixed_first_pool3'] or 0); A['max_small'] = max(A['max_small'], M['max_small_place_share'])
        A['large_small_n'] += (M['large_origin_to_small'] or 0) * n; A['down_n'] += (M['down_move_share'] or 0) * n; A['top3'] += M['top3_changed'] * n

with io.open(os.path.join(OUT, 'variants_by_region.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['region', 'variant', 'exposures', 'share_small', 'share_medium', 'share_large', 'share_unknown', 'large_origin_to_small', 'medium_origin_to_small', 'down_move_share', 'up_move_share',
                'mean_quietness', 'mean_gain', 'mean_distance_km', 'mean_base_score_70_30', 'distinct', 'distinct_small', 'top10_share', 'max_place_share', 'max_small_place_share', 'fixed_first_pool3', 'top3_changed'])
    w.writerows(rows_variant)
with io.open(os.path.join(OUT, 'premise_by_region.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['region', 'grade', 'places', 'reachable_slots', 'with_forecast', 'gain5_passed', 'qualified_after_gate', 'exposures_base', 'mean_quietness_candidate_day', 'mean_quietness_place_30d'])
    w.writerows(rows_premise)

print('\n' + '=' * 100 + '\n[10개 지역 합] 1부 전제')
for g in (1, 2, 3, 0):
    p = PREMISE
    print(f'  {GNAME[g]}: 장소 {p["places"][g]} · 닿음 {p["reach"][g]} → 자료 {p["data"][g]} ({100*p["data"][g]/max(p["reach"][g],1):.1f}%) → +5 {p["gain"][g]} ({100*p["gain"][g]/max(p["data"][g],1):.1f}%) → 자격 {p["qual"][g]}')
print('[10개 지역 합] 2부')
for v in VARIANTS:
    A = ALL[v]; n = A['exposures']
    print(f'  {v:6s} 노출비중 소{100*A["sh_소형"]/n:.1f}/중{100*A["sh_중형"]/n:.1f}/대{100*A["sh_대형"]/n:.1f}/미상{100*A["sh_미상"]/n:.1f} · 대형→소형(가중) {100*A["large_small_n"]/n:.1f} · 하향(가중) {100*A["down_n"]/n:.1f} '
          f'· 한적도 {A["mean_quietness"]/n:.2f} · 개선 {A["mean_gain"]/n:.2f} · 거리 {A["mean_distance"]/n:.2f} · 70:30점수 {A["mean_base_score"]/n:.2f} · 고유 {int(A["distinct"])} (소형 {int(A["distinct_small"])}) · 고정 최대 {100*A["fixed"]:.1f}% · 소형 1곳 최대 {100*A["max_small"]:.1f}% · 상위3 변경 {100*A["top3"]/n:.1f}%')
print(f'\n결과 → {OUT}')
