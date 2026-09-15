# -*- coding: utf-8 -*-
"""PLACE OFF 2+1 발견 추천 — 오프라인 검증 (분석가 요청 2026-09-15)

구조
  슬롯 1·2  지금 서비스 그대로(B2 · 70:30 · +5 · 15km · 분류 · Pool 3 · WeightedPicker 1.2)로 뽑은 결과의 앞 두 곳.
            발견 슬롯은 따로 난수를 쓴다 — 같은 seed에서 슬롯 1·2가 BASE와 한 글자도 달라지면 안 된다(검사한다).
  슬롯 3    발견 후보가 있으면 발견 후보, 없으면 기존 3번(fallback). 기존 결과가 2곳 이하면 발견 후보가 빈자리를 채운다.
            기존 후보가 0곳인 요청(서비스 상태가 추천 없음)은 건드리지 않고 따로 센다 — 요청문에 정해진 바가 없다.

발견 후보 (요청문 5·6절)
  - 같은 지역 카탈로그(국문 관광정보) 전체에서 고른다 — 집중률 예측 목록만 원천으로 쓰지 않는다
  - 원래 장소가 아니고 이름도 다르다 · 분류 호환(PlaceCategories.compatible) · 15km 이내
  - 비대상 분류 제외: FD · AC · EV · VE05/VE09/VE10 (PlaceCategories.NOT_FOR_COURSE · VE_NOT_TOURABLE)
  - 비대상 이름 제외: 주차장 · 화장실 · 안내소 · 안내센터 · 매표소 · 휴게소   ← 요청문 7항 "주차장 등"을 이렇게 읽었다
  - 검색량이 실제로 확인된 소형만. 이름 매칭 실패·검색량 없음은 미상 — 소형으로 치지 않는다
  - 1순위: 집중률 예측이 없는 곳. 1순위가 하나라도 있으면 1순위에서만 고른다
  - 2순위: 예측이 있고 그날 자료가 있으며 +5 개선 AND 그날 붐빔(한적도 < 35, CongestionLevel) 아님
           ("선택 날짜에 부적절하게 붐비는 경우"를 서비스 경계로 읽었다. +5만 적용했을 때 몇 곳이 더 들어오는지 함께 센다)
  - 폐업 여부는 확인할 수 없다(스냅샷에 없음) — 노출 상위 발견 장소 목록을 사람이 본다

"소형" 정의 두 벌 (경계를 새로 정하지 않기 위해)
  A  B2 등급표의 중형 하한(mid_cut) 그대로 — 검색건수 < mid_cut. 예측이 붙은 곳은 B2 등급과 같다   ← 주 정의
  B  예측 없는 곳까지 넣은 적격 카탈로그 전체에서 다시 하위 40%   ← 민감도

발견 슬롯 선택 (요청문 7절 — 세 방식 비교)
  TOP1       근접도 1위 고정
  UNIFORM3   근접도 상위 3곳 균등 무작위
  WEIGHTED3  근접도 상위 3곳, weight = max(근접도,1)^1.2 (WeightedPicker 규칙에 점수만 근접도로)
  근접도 = max(0, 100 − 5×km). 검색건수는 선택에 쓰지 않는다. 동률은 장소 ID 순.

⚠️ 검색건수는 방문 수·혼잡도·품질이 아니다. 판정 기준이 요청문에 없어 합격/탈락을 매기지 않고 수치만 낸다.
⚠️ 스냅샷만 쓴다(공사·서버 호출 없음). 서비스 코드는 건드리지 않는다.
실행: python analysis/place-scale/search_rank_discovery.py
"""
import contextlib, csv, datetime, io, json, os, pickle, random, re, statistics as st, sys, tempfile
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import search_rank_b2 as b2

SNAP = os.path.join(HERE, 'b2-runs', '20260914_225219')
OUT = os.path.join(HERE, 'b2-runs', 'discovery-' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)
TMP = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank', 'discovery-tmp'); os.makedirs(os.path.join(TMP, 'snapshots'), exist_ok=True)
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']
SIMS, LIMIT, POOL, BIAS, SEED, DISC_SEED = 40, 3, 3, 1.2, 20260914, 20260915
EXCLUDED_C1 = {'FD', 'AC', 'EV'}
FACILITY_NAME = re.compile(r'주차장|화장실|안내소|안내센터|매표소|휴게소')
METHODS = ['TOP1', 'UNIFORM3', 'WEIGHTED3']
DEFS = ['A', 'B']
CROWDED = b2.CROWDED_BELOW


def prox(d): return b2.half_up(max(0.0, min(100.0, 100.0 - d * b2.PENALTY_PER_KM)))


def pick(pool, rng=random):
    top = sorted(pool, key=lambda x: -x[0])[:POOL]
    weights = [max(x[0], 1) ** BIAS for x in top]
    roll = rng.random() * sum(weights)
    for x, w in zip(top, weights):
        roll -= w
        if roll <= 0: return x
    return top[-1]


def draw(rel, reg):                                                                  # KtoRecommendationProvider.findAlternatives
    drawn = []
    for pool in (rel, reg):
        if pool and len(drawn) < LIMIT: drawn.append(pick(pool))
    rest = [x for x in rel + reg if x not in drawn]
    while len(drawn) < LIMIT and rest:
        p = pick(rest); drawn.append(p); rest.remove(p)
    return drawn


def choose(method, pool, rng):
    ordered = sorted(pool, key=lambda x: (-prox(x[1]), x[0]))[:POOL]
    if method == 'TOP1': return ordered[0]
    if method == 'UNIFORM3': return ordered[rng.randrange(len(ordered))]
    weights = [max(prox(x[1]), 1) ** BIAS for x in ordered]
    roll = rng.random() * sum(weights)
    for x, w in zip(ordered, weights):
        roll -= w
        if roll <= 0: return x
    return ordered[-1]


def load_region(slug):
    cache = os.path.join(TMP, f'{slug}.pkl')
    if os.path.exists(cache): return pickle.load(open(cache, 'rb'))
    S, _ = b2.load_or_fetch(slug, SNAP, os.path.join(TMP, 'snapshots'), datetime.date.today())
    with contextlib.redirect_stdout(io.StringIO()):
        R = b2.analyze(slug, S, b2.find_csv(b2.REGIONS[slug][0]), TMP, SIMS)
    I = {k: R['_internals'][k] for k in ('cells', 'catalog', 'grades', 'search', 'search_all', 'status', 'grade_info', 'quiet', 'linked')}
    I['quiet'] = {k: dict(v) for k, v in I['quiet'].items()}; I['label'] = R['label']
    pickle.dump(I, open(cache, 'wb'))
    return I


def prepare(I):
    cat, status, sa = I['catalog'], I['status'], I['search_all']
    eligible = {p for p, x in cat.items() if x['c1'] not in EXCLUDED_C1 and not (x['c1'] == 'VE' and x['c2'] in b2.VE_NOT_TOURABLE)}
    facility = {p for p in eligible if FACILITY_NAME.search(cat[p]['name'])}
    eligible -= facility
    mid = I['grade_info'].get('mid_cut')
    small = {'A': {p for p in eligible if p in sa and mid is not None and sa[p] < mid}}
    gB, infoB = b2.grade_by_value({p: sa[p] for p in eligible if p in sa})
    small['B'] = {p for p, g in gB.items() if g == 1}
    nf = [p for p in eligible if status.get(p) != 'linked']
    I.update({'eligible': eligible, 'small': small, 'infoB': infoB})
    I['coverage'] = {'catalog': len(cat), 'eligible': len(eligible), 'facility_name_excluded': len(facility),
                     'eligible_forecast_linked': sum(status.get(p) == 'linked' for p in eligible), 'eligible_no_forecast': len(nf),
                     'no_forecast_with_search': sum(p in sa for p in nf), 'no_forecast_small_A': sum(p in small['A'] for p in nf),
                     'no_forecast_small_B': sum(p in small['B'] for p in nf), 'b2_mid_cut': mid, 'B_mid_cut': infoB.get('mid_cut'),
                     'b2_table_places_with_no_forecast': sum(1 for p in I['grades'] if status.get(p) != 'linked')}
    by_origin = {}
    for o in {c[0] for c in I['cells']}:
        oc = cat[o]
        by_origin[o] = [(c, b2.km(oc['xy'], cat[c]['xy'])) for c in eligible
                        if c != o and cat[c]['name'] != oc['name'] and b2.compatible(oc, cat[c])]
        by_origin[o] = [(c, d) for c, d in by_origin[o] if d <= b2.MAX_KM]
    I['reach'] = by_origin


def base_first_two(I):
    random.seed(SEED); grades = I['grades']; out = []
    for o, d, oq, rel, reg in I['cells']:
        r2 = [x for x in rel if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        g2 = [x for x in reg if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        if not (r2 or g2): continue
        for _ in range(SIMS): out.append(tuple(x[1] for x in draw(r2, g2)[:2]))
    return out


def run(I, sdef, method):
    random.seed(SEED); rng = random.Random(DISC_SEED)
    grades, quiet, status, small, cat, sa = I['grades'], I['quiet'], I['status'], I['small'][sdef], I['catalog'], I['search_all']
    m = Counter(); first_two = []
    expo_base, expo_new, disc_expo = Counter(), Counter(), Counter()
    base3_dist, slot3_dist, replaced_q, pool_sizes, fixed3 = [], [], [], [], []
    cat_mix = Counter(); disc_appear = Counter()
    for o, d, oq, rel, reg in I['cells']:
        r2 = [x for x in rel if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        g2 = [x for x in reg if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        reach = [(c, dd) for c, dd in I['reach'][o] if c in small]
        tier1 = [(c, dd) for c, dd in reach if status.get(c) != 'linked']
        tier2_gain = [(c, dd) for c, dd in reach if status.get(c) == 'linked' and d in quiet.get(c, {}) and quiet[c][d] - oq >= b2.MIN_GAIN]
        tier2 = [(c, dd) for c, dd in tier2_gain if quiet[c][d] >= CROWDED]
        if not (r2 or g2):
            m['no_congestion_candidate'] += 1; m['no_congestion_but_discovery'] += bool(tier1 or tier2); continue
        m['requests'] += 1; m['disc_avail'] += bool(tier1 or tier2); m['tier1_avail'] += bool(tier1)
        m['tier2_only_avail'] += bool(not tier1 and tier2); m['tier2_crowded_excluded'] += len(tier2_gain) - len(tier2)
        for c, _ in tier1 or tier2: disc_appear[c] += 1
        slot3_counter = Counter()
        pool_sizes.append(len(tier1 or tier2))
        for _ in range(SIMS):
            drawn = draw(r2, g2)
            first_two.append(tuple(x[1] for x in drawn[:2]))
            for x in drawn: expo_base[x[1]] += 1
            if len(drawn) >= 3: base3_dist.append(drawn[2][3])
            m['base_full3'] += len(drawn) >= 3
            ids12 = {x[1] for x in drawn[:2]}
            for x in drawn[:2]: expo_new[x[1]] += 1
            p1 = [x for x in tier1 if x[0] not in ids12]; p2 = [x for x in tier2 if x[0] not in ids12]
            pool = p1 or p2
            if pool:
                c, dd = choose(method, pool, rng)
                m['slot3_tier1' if p1 else 'slot3_tier2'] += 1
                expo_new[c] += 1; disc_expo[c] += 1; slot3_dist.append(dd); slot3_counter[c] += 1
                cat_mix[cat[c]['c1']] += 1
                if len(drawn) >= 3: replaced_q.append(drawn[2][2]); m['replaced_base3'] += 1
                else: m['filled_empty'] += 1
                m['new_full3'] += len(drawn[:2]) + 1 >= 3
                m['cards_forecast'] += len(drawn[:2]) + (status.get(c) == 'linked'); m['cards'] += len(drawn[:2]) + 1
            else:
                if len(drawn) >= 3:
                    m['slot3_fallback'] += 1; expo_new[drawn[2][1]] += 1; slot3_dist.append(drawn[2][3])
                else:
                    m['slot3_empty'] += 1
                m['new_full3'] += len(drawn) >= 3
                m['cards_forecast'] += len(drawn); m['cards'] += len(drawn)
        if len(tier1 or tier2) >= POOL and slot3_counter: fixed3.append(max(slot3_counter.values()) / SIMS)
    sims = m['requests'] * SIMS
    total_new, total_base, total_disc = sum(expo_new.values()), sum(expo_base.values()), sum(disc_expo.values())
    hhi = lambda cnt, tot: sum((v / tot) ** 2 for v in cnt.values()) if tot else None
    return {'requests': m['requests'], 'no_congestion_candidate': m['no_congestion_candidate'], 'no_congestion_but_discovery': m['no_congestion_but_discovery'],
            'disc_avail_rate': m['disc_avail'] / m['requests'], 'tier1_avail_rate': m['tier1_avail'] / m['requests'], 'tier2_only_avail_rate': m['tier2_only_avail'] / m['requests'],
            'tier2_crowded_excluded_slots': m['tier2_crowded_excluded'],
            'slot3_tier1': m['slot3_tier1'] / sims, 'slot3_tier2': m['slot3_tier2'] / sims, 'slot3_fallback': m['slot3_fallback'] / sims, 'slot3_empty': m['slot3_empty'] / sims,
            'replaced_base3': m['replaced_base3'] / sims, 'filled_empty': m['filled_empty'] / sims,
            'full3_base': m['base_full3'] / sims, 'full3_new': m['new_full3'] / sims,
            'forecast_card_share': m['cards_forecast'] / m['cards'],
            'distinct_base': len(expo_base), 'distinct_new': len(expo_new), 'distinct_disc': len(disc_expo),
            'distinct_disc_no_forecast': sum(status.get(c) != 'linked' for c in disc_expo), 'new_places_vs_base': len(set(expo_new) - set(expo_base)),
            'hhi_base': hhi(expo_base, total_base), 'hhi_new': hhi(expo_new, total_new), 'hhi_disc': hhi(disc_expo, total_disc),
            'max_disc_place_share_of_slot3': max(disc_expo.values()) / total_disc if total_disc else None,
            'max_disc_place_share_of_all': max(disc_expo.values()) / total_new if total_disc else None,
            'fixed_slot3_pool3': st.mean(fixed3) if fixed3 else None,
            'mean_dist_base_slot3': st.mean(base3_dist) if base3_dist else None, 'mean_dist_new_slot3': st.mean(slot3_dist) if slot3_dist else None,
            'mean_quietness_replaced_base3': st.mean(replaced_q) if replaced_q else None, 'median_disc_pool': st.median(pool_sizes) if pool_sizes else None,
            'cat_mix': dict(cat_mix), 'first_two': first_two, 'disc_expo': disc_expo, 'disc_appear': disc_appear}


# ── 실행 ───────────────────────────────────────────────────────────────
regions = {}
for slug in SLUGS:
    I = load_region(slug); prepare(I); regions[slug] = I
    print(f'[준비] {I["label"]} 적격 {I["coverage"]["eligible"]} · 예측 없음 {I["coverage"]["eligible_no_forecast"]} · 그중 검색량 확인 {I["coverage"]["no_forecast_with_search"]} '
          f'· 소형 A {I["coverage"]["no_forecast_small_A"]} / B {I["coverage"]["no_forecast_small_B"]} · B2 표에 든 예측 없는 곳 {I["coverage"]["b2_table_places_with_no_forecast"]}', flush=True)

R = {(s, d, mth): run(regions[s], d, mth) for s in SLUGS for d in DEFS for mth in METHODS}
identical = {s: base_first_two(regions[s]) == R[(s, 'A', 'WEIGHTED3')]['first_two'] == R[(s, 'A', 'TOP1')]['first_two'] == R[(s, 'B', 'UNIFORM3')]['first_two'] for s in SLUGS}
print('\n[검사] 슬롯 1·2가 BASE와 같은가:', identical)

SUMMARY_KEYS = ['requests', 'no_congestion_candidate', 'no_congestion_but_discovery', 'disc_avail_rate', 'tier1_avail_rate', 'tier2_only_avail_rate', 'tier2_crowded_excluded_slots',
                'slot3_tier1', 'slot3_tier2', 'slot3_fallback', 'slot3_empty', 'replaced_base3', 'filled_empty', 'full3_base', 'full3_new', 'forecast_card_share',
                'distinct_base', 'distinct_new', 'distinct_disc', 'distinct_disc_no_forecast', 'new_places_vs_base', 'hhi_base', 'hhi_new', 'hhi_disc',
                'max_disc_place_share_of_slot3', 'max_disc_place_share_of_all', 'fixed_slot3_pool3', 'mean_dist_base_slot3', 'mean_dist_new_slot3',
                'mean_quietness_replaced_base3', 'median_disc_pool']
with io.open(os.path.join(OUT, 'methods_by_region.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['region', 'small_definition', 'method'] + SUMMARY_KEYS + ['category_mix'])
    for (s, d, mth), x in R.items(): w.writerow([regions[s]['label'], d, mth] + [x[k] for k in SUMMARY_KEYS] + [json.dumps(x['cat_mix'], ensure_ascii=False)])
with io.open(os.path.join(OUT, 'coverage.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    keys = list(regions[SLUGS[0]]['coverage']); w = csv.writer(f); w.writerow(['region'] + keys)
    for s in SLUGS: w.writerow([regions[s]['label']] + [regions[s]['coverage'][k] for k in keys])


def agg(d, mth):
    X = {s: R[(s, d, mth)] for s in SLUGS}; req = {s: X[s]['requests'] for s in SLUGS}; N = sum(req.values())
    wm = lambda k: sum((X[s][k] or 0) * req[s] for s in SLUGS if X[s][k] is not None) / sum(req[s] for s in SLUGS if X[s][k] is not None)
    out = {k: wm(k) for k in ('disc_avail_rate', 'tier1_avail_rate', 'tier2_only_avail_rate', 'slot3_tier1', 'slot3_tier2', 'slot3_fallback', 'slot3_empty',
                              'replaced_base3', 'filled_empty', 'full3_base', 'full3_new', 'forecast_card_share', 'hhi_base', 'hhi_new', 'hhi_disc',
                              'mean_dist_base_slot3', 'mean_dist_new_slot3', 'mean_quietness_replaced_base3')}
    out.update({'requests': N, 'distinct_base': sum(X[s]['distinct_base'] for s in SLUGS), 'distinct_new': sum(X[s]['distinct_new'] for s in SLUGS),
                'distinct_disc': sum(X[s]['distinct_disc'] for s in SLUGS), 'distinct_disc_no_forecast': sum(X[s]['distinct_disc_no_forecast'] for s in SLUGS),
                'new_places_vs_base': sum(X[s]['new_places_vs_base'] for s in SLUGS),
                'max_disc_place_share_of_slot3_region_max': max(X[s]['max_disc_place_share_of_slot3'] or 0 for s in SLUGS),
                'max_disc_place_share_of_all_region_max': max(X[s]['max_disc_place_share_of_all'] or 0 for s in SLUGS),
                'fixed_slot3_pool3_region_max': max(X[s]['fixed_slot3_pool3'] or 0 for s in SLUGS),
                'no_congestion_but_discovery': sum(X[s]['no_congestion_but_discovery'] for s in SLUGS), 'no_congestion_candidate': sum(X[s]['no_congestion_candidate'] for s in SLUGS),
                'tier2_crowded_excluded_slots': sum(X[s]['tier2_crowded_excluded_slots'] for s in SLUGS)})
    return out


cov = {k: sum(regions[s]['coverage'][k] or 0 for s in SLUGS) for k in ('eligible', 'facility_name_excluded', 'eligible_forecast_linked', 'eligible_no_forecast',
                                                                        'no_forecast_with_search', 'no_forecast_small_A', 'no_forecast_small_B', 'b2_table_places_with_no_forecast')}
print(f'\n[자료 범위 · 10개 지역 합] {cov}')
summary = {'coverage_total': cov, 'slot12_identical': identical}
for d in DEFS:
    print(f'\n[소형 정의 {d}]')
    for mth in METHODS:
        a = agg(d, mth); summary[f'{d}_{mth}'] = a
        print(f'  {mth:9s} 발견 가능 {100*a["disc_avail_rate"]:.1f}% (1순위 {100*a["tier1_avail_rate"]:.1f}% · 2순위만 {100*a["tier2_only_avail_rate"]:.1f}%) '
              f'· 슬롯3 1순위 {100*a["slot3_tier1"]:.1f}% / 2순위 {100*a["slot3_tier2"]:.1f}% / fallback {100*a["slot3_fallback"]:.1f}% / 빈칸 {100*a["slot3_empty"]:.1f}% '
              f'· 3곳 {100*a["full3_base"]:.1f}→{100*a["full3_new"]:.1f}% · 예측 붙은 카드 {100*a["forecast_card_share"]:.1f}% '
              f'· 고유 {a["distinct_base"]}→{a["distinct_new"]} (발견 {a["distinct_disc"]}, 예측 없음 {a["distinct_disc_no_forecast"]}, 새로 보이는 곳 {a["new_places_vs_base"]}) '
              f'· HHI 전체 {a["hhi_base"]:.4f}→{a["hhi_new"]:.4f} · 발견 슬롯 HHI {a["hhi_disc"]:.4f} · 발견 1곳 최대(슬롯3 중) {100*a["max_disc_place_share_of_slot3_region_max"]:.1f}% '
              f'· 발견 고정률 최대 {100*a["fixed_slot3_pool3_region_max"]:.1f}% · 슬롯3 거리 {a["mean_dist_base_slot3"]:.2f}→{a["mean_dist_new_slot3"]:.2f}km '
              f'· 밀려난 기존 3번 평균 한적도 {a["mean_quietness_replaced_base3"] or 0:.1f}')
    print(f'  기존 후보 0곳인데 발견 후보는 있는 요청 {a["no_congestion_but_discovery"]}/{a["no_congestion_candidate"]} · 2순위에서 붐빔이라 뺀 후보 자리 {a["tier2_crowded_excluded_slots"]}')

print('\n[지역별 · 정의 A · WEIGHTED3] 발견 가능 · 1순위 · fallback · 발견 1곳 최대 · 발견 고정률 · 거리')
for s in SLUGS:
    x = R[(s, 'A', 'WEIGHTED3')]
    print(f'  {regions[s]["label"]:5s} {100*x["disc_avail_rate"]:5.1f}% · 1순위 {100*x["tier1_avail_rate"]:5.1f}% · fallback {100*x["slot3_fallback"]:5.1f}% · 발견 1곳 최대 {100*(x["max_disc_place_share_of_slot3"] or 0):5.1f}% '
          f'· 고정률 {100*(x["fixed_slot3_pool3"] or 0):5.1f}% · 거리 {x["mean_dist_new_slot3"] or 0:.2f}km · 발견 장소 {x["distinct_disc"]} (분류 {x["cat_mix"]})')

rows = []
print('\n[감사 · 정의 A · WEIGHTED3] 지역별 발견 노출 상위 5곳 (이름 · 분류 · 검색 · 예측 · 슬롯3 발견 노출 중 비중)')
for s in SLUGS:
    I = regions[s]; x = R[(s, 'A', 'WEIGHTED3')]; tot = sum(x['disc_expo'].values()) or 1
    for mth in METHODS:
        y = R[(s, 'A', mth)]; t = sum(y['disc_expo'].values()) or 1
        for c, v in y['disc_expo'].most_common():
            rows.append([I['label'], mth, c, I['catalog'][c]['name'], I['catalog'][c]['c1'], I['catalog'][c]['c2'], I['search_all'].get(c, ''),
                         I['status'].get(c, ''), y['disc_appear'][c], v, round(v / t, 4)])
    top = [(I['catalog'][c]['name'], f'{I["catalog"][c]["c1"]}/{I["catalog"][c]["c2"]}', I['search_all'].get(c), '예측O' if I['status'].get(c) == 'linked' else '예측X', f'{100*v/tot:.1f}%')
           for c, v in x['disc_expo'].most_common(5)]
    print(f'  {I["label"]:5s} {top}')
with io.open(os.path.join(OUT, 'discovery_places.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['region', 'method', 'place_id', 'place_name', 'c1', 'c2', 'search_count', 'forecast_status', 'requests_as_discovery_candidate', 'slot3_exposures', 'share_of_slot3_discovery'])
    w.writerows(rows)
json.dump({'snapshot': SNAP, 'seed': SEED, 'discovery_seed': DISC_SEED, 'sims': SIMS, 'summary': summary,
           'coverage_by_region': {regions[s]['label']: regions[s]['coverage'] for s in SLUGS}},
          io.open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
print(f'\n결과 -> {OUT}')
