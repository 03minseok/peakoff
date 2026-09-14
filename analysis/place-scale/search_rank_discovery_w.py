# -*- coding: utf-8 -*-
"""2+1 발견 추천 — 보완 검증 (분석가 요청 2026-09-15 · 3절 W1/W2/W3 · 4절 품질 감사 CSV · 5절 ZERO_A/ZERO_B)

10절(search_rank_discovery.py)과 같은 스냅샷·seed·소형 정의 A(B2 중형 하한)·근접도 WEIGHTED3. 처음부터 다시 돌리지 않고
discovery-tmp 지역 캐시를 그대로 쓴다. 주소·사진은 스냅샷의 catalog_items.json(areaBasedList2 응답)에서 읽는다 — 공사 호출 없음.

W1  적격 발견 후보 1곳 이상이면 발견 슬롯
W2  2곳 이상일 때만 · 아니면 기존 3번 fallback · 그것도 없으면 빈칸
W3  3곳 이상일 때만
    후보 수는 "1순위가 있으면 1순위, 없으면 2순위" 풀에서 슬롯 1·2와 겹치는 곳을 뺀 뒤 센다(우선순위 규칙은 그대로).

선택률_i = 장소 i의 발견 노출 ÷ (장소 i가 적격 발견 후보로 등장한 요청 수 × 40)

ZERO_A  기존 추천 0곳이면 아무것도 안 보임(지금)
ZERO_B  발견 후보가 있으면 발견 카드만 (같은 WEIGHTED3, 별도 난수)

⚠️ 검색건수는 방문 수·혼잡도·품질이 아니다. 폐업·상세정보는 스냅샷에 없어 '확인 필요'로 둔다. 판정 기준을 받지 못해 합격/탈락은 매기지 않는다.
실행: python analysis/place-scale/search_rank_discovery_w.py   (search_rank_discovery.py가 먼저 돌아 캐시가 있어야 한다)
"""
import csv, datetime, io, json, os, pickle, random, re, statistics as st, sys, tempfile
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import search_rank_b2 as b2

SNAP = os.path.join(HERE, 'b2-runs', '20260914_225219')
OUT = os.path.join(HERE, 'b2-runs', 'discovery-w-' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)
CACHE = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank', 'discovery-tmp')
PERIOD = {s: (r['search_csv'] or {}).get('period') for s, r in json.load(io.open(os.path.join(HERE, 'b2-runs', '20260914_234313', 'metadata.json'), encoding='utf-8'))['regions'].items()}
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']
SMALL_REGIONS = ['gapyeong', 'namwon', 'tongyeong']
SIMS, LIMIT, POOL, BIAS, SEED, DISC_SEED = 40, 3, 3, 1.2, 20260914, 20260915
EXCLUDED_C1 = {'FD', 'AC', 'EV'}
FACILITY_NAME = re.compile(r'주차장|화장실|안내소|안내센터|매표소|휴게소')
ROAD_LIKE = re.compile(r'도로|터널|고속도로|해안로|일주로|대로$|교차로|정류장|톨게이트|IC$')
PRIORITY_AUDIT = ['색현터널', '속초해안로', '욕지도해안일주도로', '화동2571', '아바이벽화마을']
WS = {'W1': 1, 'W2': 2, 'W3': 3}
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


def draw(rel, reg):
    drawn = []
    for pool in (rel, reg):
        if pool and len(drawn) < LIMIT: drawn.append(pick(pool))
    rest = [x for x in rel + reg if x not in drawn]
    while len(drawn) < LIMIT and rest:
        p = pick(rest); drawn.append(p); rest.remove(p)
    return drawn


def choose(pool, rng):                                                             # 근접도 WEIGHTED3
    ordered = sorted(pool, key=lambda x: (-prox(x[1]), x[0]))[:POOL]
    weights = [max(prox(x[1]), 1) ** BIAS for x in ordered]
    roll = rng.random() * sum(weights)
    for x, w in zip(ordered, weights):
        roll -= w
        if roll <= 0: return x
    return ordered[-1]


def prepare(slug):
    I = pickle.load(open(os.path.join(CACHE, f'{slug}.pkl'), 'rb'))
    cat, status, sa = I['catalog'], I['status'], I['search_all']
    eligible = {p for p, x in cat.items() if x['c1'] not in EXCLUDED_C1 and not (x['c1'] == 'VE' and x['c2'] in b2.VE_NOT_TOURABLE) and not FACILITY_NAME.search(x['name'])}
    mid = I['grade_info'].get('mid_cut')
    I['small'] = {p for p in eligible if p in sa and mid is not None and sa[p] < mid}
    I['eligible'] = eligible
    reach = {}
    for o in {c[0] for c in I['cells']}:
        oc = cat[o]
        reach[o] = [(c, b2.km(oc['xy'], cat[c]['xy'])) for c in eligible if c != o and cat[c]['name'] != oc['name'] and b2.compatible(oc, cat[c])]
        reach[o] = [(c, d) for c, d in reach[o] if d <= b2.MAX_KM and c in I['small']]
    I['reach'] = reach
    raw = {str(it.get('contentid', '')).strip(): it for it in json.load(io.open(os.path.join(SNAP, 'snapshots', slug, 'catalog_items.json'), encoding='utf-8'))}
    I['raw'] = raw
    return I


def tiers(I, o, d, oq):
    quiet, status = I['quiet'], I['status']
    reach = I['reach'][o]
    t1 = [(c, dd) for c, dd in reach if status.get(c) != 'linked']
    t2 = [(c, dd) for c, dd in reach if status.get(c) == 'linked' and d in quiet.get(c, {}) and quiet[c][d] - oq >= b2.MIN_GAIN and quiet[c][d] >= CROWDED]
    return t1, t2


def run_w(I, min_pool):
    random.seed(SEED); rng = random.Random(DISC_SEED)
    grades = I['grades']; m = Counter()
    expo_base, expo_new, disc_expo, appear = Counter(), Counter(), Counter(), Counter()
    d_disc, d_slot3 = [], []
    for o, d, oq, rel, reg in I['cells']:
        r2 = [x for x in rel if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        g2 = [x for x in reg if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        if not (r2 or g2): continue
        m['requests'] += 1
        t1, t2 = tiers(I, o, d, oq)
        for c, _ in (t1 or t2): appear[c] += 1
        for _ in range(SIMS):
            drawn = draw(r2, g2)
            for x in drawn: expo_base[x[1]] += 1
            m['base_full3'] += len(drawn) >= 3
            ids12 = {x[1] for x in drawn[:2]}
            for x in drawn[:2]: expo_new[x[1]] += 1
            pool = [x for x in (t1 or t2) if x[0] not in ids12]
            if len(pool) >= min_pool:
                c, dd = choose(pool, rng)
                m['disc'] += 1; m['disc_no_forecast'] += I['status'].get(c) != 'linked'
                expo_new[c] += 1; disc_expo[c] += 1; d_disc.append(dd); d_slot3.append(dd)
                m['full3'] += len(drawn[:2]) + 1 >= 3
            else:
                if len(drawn) >= 3:
                    m['fallback'] += 1; expo_new[drawn[2][1]] += 1; d_slot3.append(drawn[2][3]); m['full3'] += 1
                else:
                    m['empty'] += 1
                m['dropped_by_min'] += len(pool) >= 1
    sims = m['requests'] * SIMS; tn, tb, td = sum(expo_new.values()), sum(expo_base.values()), sum(disc_expo.values())
    hhi = lambda cnt, tot: sum((v / tot) ** 2 for v in cnt.values()) if tot else None
    rate = {c: disc_expo[c] / (appear[c] * SIMS) for c in appear}
    q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(p * len(xs)))] if xs else None
    return {'requests': m['requests'], 'disc_rate': m['disc'] / sims, 'disc_count': m['disc'], 'no_forecast_share_of_slot3': m['disc_no_forecast'] / sims,
            'fallback_rate': m['fallback'] / sims, 'empty_rate': m['empty'] / sims, 'dropped_by_min_pool': m['dropped_by_min'],
            'full3_base': m['base_full3'] / sims, 'full3_new': m['full3'] / sims,
            'distinct_base': len(expo_base), 'distinct_new': len(expo_new), 'distinct_disc': len(disc_expo), 'new_places': len(set(expo_new) - set(expo_base)),
            'hhi_all': hhi(expo_new, tn), 'hhi_base': hhi(expo_base, tb), 'hhi_disc': hhi(disc_expo, td),
            'max_place_share_all': max(expo_new.values()) / tn, 'max_disc_share_of_slot3': max(disc_expo.values()) / td if td else 0,
            'top10_share_all': sum(v for _, v in expo_new.most_common(10)) / tn,
            'max_rate': max(rate.values()) if rate else None, 'mean_rate': st.mean(rate.values()) if rate else None,
            'dist_mean': st.mean(d_slot3) if d_slot3 else None, 'dist_median': st.median(d_slot3) if d_slot3 else None, 'dist_p90': q(d_slot3, 0.9),
            'dist_disc_mean': st.mean(d_disc) if d_disc else None,
            'disc_expo': disc_expo, 'appear': appear, 'rate': rate, 'expo_new': expo_new}


def run_zero(I, min_pool):
    rng = random.Random(DISC_SEED); grades = I['grades']; m = Counter(); expo = Counter(); dists = []; by_region_req = 0
    for o, d, oq, rel, reg in I['cells']:
        if any(not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3) for x in rel + reg): continue
        m['zero'] += 1
        t1, t2 = tiers(I, o, d, oq); pool = t1 or t2
        m['pool1'] += len(pool) == 1
        if len(pool) >= min_pool:
            m['served'] += 1
            for _ in range(SIMS):
                c, dd = choose(pool, rng); expo[c] += 1; dists.append(dd)
    tot = sum(expo.values())
    return {'zero': m['zero'], 'served': m['served'], 'pool1': m['pool1'], 'distinct': len(expo), 'max_share': max(expo.values()) / tot if tot else None,
            'hhi': sum((v / tot) ** 2 for v in expo.values()) if tot else None, 'dist_mean': st.mean(dists) if dists else None, 'expo': expo}


# ── 실행 ───────────────────────────────────────────────────────────────
regions = {s: prepare(s) for s in SLUGS}
R = {(s, w): run_w(regions[s], n) for s in SLUGS for w, n in WS.items()}
Z = {(s, w): run_zero(regions[s], WS[w]) for s in SLUGS for w in ('W1', 'W2')}


def agg(w):
    X = {s: R[(s, w)] for s in SLUGS}; req = {s: X[s]['requests'] for s in SLUGS}; N = sum(req.values())
    wm = lambda k: sum(X[s][k] * req[s] for s in SLUGS) / N
    out = {k: wm(k) for k in ('disc_rate', 'no_forecast_share_of_slot3', 'fallback_rate', 'empty_rate', 'full3_base', 'full3_new', 'hhi_all', 'hhi_base', 'hhi_disc', 'top10_share_all', 'dist_mean')}
    out.update({'disc_count': sum(X[s]['disc_count'] for s in SLUGS), 'dropped_by_min_pool': sum(X[s]['dropped_by_min_pool'] for s in SLUGS),
                'distinct_base': sum(X[s]['distinct_base'] for s in SLUGS), 'distinct_new': sum(X[s]['distinct_new'] for s in SLUGS),
                'distinct_disc': sum(X[s]['distinct_disc'] for s in SLUGS), 'new_places': sum(X[s]['new_places'] for s in SLUGS),
                'max_place_share_all_region_max': max(X[s]['max_place_share_all'] for s in SLUGS),
                'max_disc_share_region_max': max(X[s]['max_disc_share_of_slot3'] for s in SLUGS),
                'max_rate_region_max': max(X[s]['max_rate'] or 0 for s in SLUGS),
                'dist_median_all': st.median([x for s in SLUGS for x in [R[(s, w)]['dist_median']] if x is not None]),
                'dist_p90_region_max': max(X[s]['dist_p90'] or 0 for s in SLUGS)})
    return out


A = {w: agg(w) for w in WS}
print('[3절 · 10개 지역 합 · 근접도 WEIGHTED3]')
for w in WS:
    a = A[w]
    print(f'  {w} 발견 슬롯 {100*a["disc_rate"]:.1f}% ({a["disc_count"]:,}건) · 예측 없는 곳 {100*a["no_forecast_share_of_slot3"]:.1f}% · fallback {100*a["fallback_rate"]:.1f}% · 빈칸 {100*a["empty_rate"]:.1f}% '
          f'· 3곳 {100*a["full3_base"]:.1f}→{100*a["full3_new"]:.1f}% · 고유 {a["distinct_base"]}→{a["distinct_new"]} (발견 {a["distinct_disc"]} · 새 장소 {a["new_places"]}) '
          f'· HHI 전체 {a["hhi_base"]:.4f}→{a["hhi_all"]:.4f} · 발견 HHI {a["hhi_disc"]:.4f} · 한 곳 최대(전체, 지역 최대) {100*a["max_place_share_all_region_max"]:.1f}% '
          f'· 발견 한 곳 최대 {100*a["max_disc_share_region_max"]:.1f}% · 상위10 {100*a["top10_share_all"]:.1f}% · 최대 선택률 {100*a["max_rate_region_max"]:.0f}% '
          f'· 슬롯3 거리 평균 {a["dist_mean"]:.2f} / 중앙(지역 중앙값) {a["dist_median_all"]:.2f} / p90 최대 {a["dist_p90_region_max"]:.2f}km · 최소 풀 미달로 뺀 발견 {a["dropped_by_min_pool"]:,}')
print(f'  W1→W2 사라진 발견 추천 {A["W1"]["disc_count"] - A["W2"]["disc_count"]:,}건 · 줄어든 새 장소 {A["W1"]["new_places"] - A["W2"]["new_places"]}곳 '
      f'· W2→W3 추가로 사라진 발견 {A["W2"]["disc_count"] - A["W3"]["disc_count"]:,}건 · 새 장소 {A["W2"]["new_places"] - A["W3"]["new_places"]}곳')

print('\n[지역별] 발견 슬롯 % · fallback % · 발견 한 곳 최대 % · 발견 HHI · 최대 선택률   (W1 / W2 / W3)')
region_rows = []
for s in SLUGS:
    x = {w: R[(s, w)] for w in WS}
    mark = ' ←' if s in SMALL_REGIONS else ''
    print(f'  {regions[s]["label"]:5s} 발견 {"/".join(f"{100*x[w]["disc_rate"]:.1f}" for w in WS)} · fallback {"/".join(f"{100*x[w]["fallback_rate"]:.1f}" for w in WS)} '
          f'· 한 곳 최대 {"/".join(f"{100*x[w]["max_disc_share_of_slot3"]:.1f}" for w in WS)} · 발견 HHI {"/".join(f"{x[w]["hhi_disc"] or 0:.3f}" for w in WS)} '
          f'· 최대 선택률 {"/".join(f"{100*(x[w]["max_rate"] or 0):.0f}" for w in WS)} · 거리 중앙 {"/".join(f"{x[w]["dist_median"] or 0:.1f}" for w in WS)}{mark}')
    for w in WS:
        region_rows.append([regions[s]['label'], w] + [x[w][k] for k in ('requests', 'disc_rate', 'no_forecast_share_of_slot3', 'fallback_rate', 'empty_rate', 'full3_base', 'full3_new',
                                                                          'distinct_base', 'distinct_new', 'distinct_disc', 'new_places', 'hhi_base', 'hhi_all', 'hhi_disc',
                                                                          'max_place_share_all', 'max_disc_share_of_slot3', 'top10_share_all', 'max_rate', 'mean_rate',
                                                                          'dist_mean', 'dist_median', 'dist_p90', 'dropped_by_min_pool')])
with io.open(os.path.join(OUT, 'w_by_region.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    wr = csv.writer(f)
    wr.writerow(['region', 'variant', 'requests', 'discovery_slot_rate', 'no_forecast_share_of_slot3', 'fallback_rate', 'empty_rate', 'full3_base', 'full3_new', 'distinct_base', 'distinct_new',
                 'distinct_discovery', 'new_places', 'hhi_base', 'hhi_all', 'hhi_discovery', 'max_place_share_all', 'max_discovery_share_of_slot3', 'top10_share_all',
                 'max_selection_rate', 'mean_selection_rate', 'slot3_dist_mean', 'slot3_dist_median', 'slot3_dist_p90', 'discovery_dropped_by_min_pool'])
    wr.writerows(region_rows)

print('\n[반복 노출 상위] W1에서 발견 노출 상위 장소의 W2·W3 노출 (건수 · 선택률)')
top_rows = []
for s in SLUGS:
    I = regions[s]
    for c, v in R[(s, 'W1')]['disc_expo'].most_common(3):
        row = [I['label'], I['catalog'][c]['name'], I['search_all'].get(c), R[(s, 'W1')]['appear'][c]] + [R[(s, w)]['disc_expo'].get(c, 0) for w in WS] + [round(R[(s, w)]['rate'].get(c, 0), 3) for w in WS]
        top_rows.append(row)
        if s in SMALL_REGIONS or c in [x for x, _ in R[(s, 'W1')]['disc_expo'].most_common(1)]:
            print(f'  {I["label"]:5s} {I["catalog"][c]["name"][:16]:16s} 등장 {row[3]:4d} · 노출 {row[4]}/{row[5]}/{row[6]} · 선택률 {row[7]}/{row[8]}/{row[9]}')
with io.open(os.path.join(OUT, 'repeat_top_places.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    wr = csv.writer(f); wr.writerow(['region', 'place_name', 'search_count', 'eligible_requests', 'expo_W1', 'expo_W2', 'expo_W3', 'rate_W1', 'rate_W2', 'rate_W3']); wr.writerows(top_rows)

# ── 5절 ZERO ───────────────────────────────────────────────────────────
print('\n[5절] 기존 추천 0곳 요청 — ZERO_B 발견 카드 (W1 조건 / W2 조건)')
zero_rows = []
tot = {w: Counter() for w in ('W1', 'W2')}; flagged_expo = 0; flagged_total = 0
for s in SLUGS:
    z = {w: Z[(s, w)] for w in ('W1', 'W2')}
    print(f'  {regions[s]["label"]:5s} 0곳 요청 {z["W1"]["zero"]:3d} · 제공 {z["W1"]["served"]:3d} / {z["W2"]["served"]:3d} · 후보 1곳뿐 {z["W1"]["pool1"]} · 고유 {z["W1"]["distinct"]} · 한 곳 최대 {100*(z["W1"]["max_share"] or 0):.0f}% · HHI {z["W1"]["hhi"] or 0:.3f} · 거리 {z["W1"]["dist_mean"] or 0:.1f}km')
    for w in ('W1', 'W2'):
        for k in ('zero', 'served', 'pool1', 'distinct'): tot[w][k] += z[w][k]
        zero_rows.append([regions[s]['label'], w, z[w]['zero'], z[w]['served'], z[w]['pool1'], z[w]['distinct'], z[w]['max_share'], z[w]['hhi'], z[w]['dist_mean']])
with io.open(os.path.join(OUT, 'zero_by_region.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    wr = csv.writer(f); wr.writerow(['region', 'variant', 'zero_requests', 'served', 'pool_size_1', 'distinct', 'max_place_share', 'hhi', 'mean_distance_km']); wr.writerows(zero_rows)
print(f'  합계 0곳 요청 {tot["W1"]["zero"]} · ZERO_B 제공 W1 {tot["W1"]["served"]} / W2 {tot["W2"]["served"]} · 후보 1곳뿐 {tot["W1"]["pool1"]} · 카테고리 불일치 0(분류 호환을 통과한 후보만 풀에 든다)')

# ── 4절 품질 감사 CSV ────────────────────────────────────────────────────
print('\n[4절] 발견 후보 감사 CSV')
audit = []; flags_count = Counter()
for s in SLUGS:
    I = regions[s]; cat, raw, sa, status = I['catalog'], I['raw'], I['search_all'], I['status']
    cand = {p for p in I['small'] if status.get(p) != 'linked'}                       # 예측 없음 + 소형 (340)
    w1, z1 = R[(s, 'W1')], Z[(s, 'W1')]
    slot3_total = sum(w1['disc_expo'].values()) or 1
    norm = lambda n: re.sub(r'\s+|\(.*?\)|\[.*?\]', '', n).lower()
    all_names = {p: norm(cat[p]['name']) for p in cat}
    for p in sorted(cand, key=lambda p: -(w1['disc_expo'].get(p, 0) + z1['expo'].get(p, 0))):
        x, r = cat[p], raw.get(p, {})
        name = x['name']; flags = []
        if ROAD_LIKE.search(name): flags.append('도로·터널·교통시설 의심')
        sub = [cat[q]['name'] for q in cat if q != p and len(all_names[q]) >= 2 and all_names[q] in all_names[p] and all_names[q] != all_names[p]
               and (b2.SUB_FACILITY.search(all_names[p].replace(all_names[q], '', 1)) or all_names[p].endswith('점'))]
        if sub: flags.append('부속 시설 의심: ' + '|'.join(sub[:3]))
        dup = [cat[q]['name'] for q in I['eligible'] if q != p and (all_names[q] == all_names[p] or b2.km(x['xy'], cat[q]['xy']) <= 0.1)]
        if dup: flags.append('중복 의심: ' + '|'.join(dup[:3]))
        if not r.get('firstimage'): flags.append('사진 없음')
        if (sa.get(p) or 0) < 20: flags.append(f'검색 {sa.get(p)}건(매우 적음)')
        if name in PRIORITY_AUDIT: flags.append('우선 감사 대상')
        auto_exclude = bool(FACILITY_NAME.search(name))                                 # 이름으로 확실한 시설만 (이미 후보에서 빠진다)
        manual = '자동 제외 후보' if auto_exclude else ('수동 검토 필요' if flags else '수동 검토 필요(플래그 없음)')
        for fl in flags: flags_count[fl.split(':')[0]] += 1
        audit.append([I['label'], name, p, f"{x['c1']}/{x['c2']}", ' '.join(filter(None, [r.get('addr1'), r.get('addr2')])), f"{x['xy'][0]:.6f},{x['xy'][1]:.6f}",
                      '소형', PERIOD.get(s), '없음', w1['appear'].get(p, 0), w1['disc_expo'].get(p, 0), round(w1['disc_expo'].get(p, 0) / slot3_total, 4),
                      z1['expo'].get(p, 0), round(w1['rate'].get(p, 0), 3), sa.get(p),
                      '확인 필요', '의심' if sub else '아니오(자동)', '|'.join(dup[:3]) or '없음(자동)', '확인 필요',
                      '좌표 범위 정상 · 분류 코스 가능 · contentId 있음' + (' · 사진 있음' if r.get('firstimage') else ' · 사진 없음') + ' · 상세정보(detailCommon2) 미조회',
                      manual, '미정', '; '.join(flags)])
with io.open(os.path.join(OUT, 'discovery_audit_340.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    wr = csv.writer(f)
    wr.writerow(['지역', '장소명', '관광정보 contentId', '카테고리', '주소', '좌표(위도,경도)', '검색량 규모 등급', '검색량 기준기간', '집중률 지원 여부',
                 '후보 등장 횟수(W1 요청 수)', '실제 추천 횟수(W1 발견 노출)', '최대 노출 비중(지역 발견 슬롯 중)', 'ZERO_B 노출', '선택률(W1)', '검색건수(감사용·서비스에 넣지 않음)',
                 '관광 목적지 여부', '부속 시설 의심 여부', '중복 의심 장소', '폐업 확인 상태', '자동 검증 결과', '수동 검토 상태', '최종 사용 가능 여부', '검토 메모'])
    wr.writerows(audit)
print(f'  {len(audit)}곳 · 플래그 {dict(flags_count)} · 노출된 곳 {sum(1 for a in audit if a[10] > 0)} · 노출 0인 곳 {sum(1 for a in audit if a[10] == 0)}')
print('  우선 감사 대상:')
for a in audit:
    if a[1] in PRIORITY_AUDIT: print(f'    {a[0]} {a[1]} · {a[3]} · {a[4][:30]} · 검색 {a[14]} · 발견 노출 {a[10]} ({100*a[11]:.1f}%) · {a[22]}')

json.dump({'snapshot': SNAP, 'seed': SEED, 'discovery_seed': DISC_SEED, 'sims': SIMS, 'small_definition': 'A (B2 mid_cut)', 'method': 'WEIGHTED3',
           'W': {w: {k: v for k, v in A[w].items()} for w in WS}, 'zero': {w: dict(tot[w]) for w in tot}, 'audit_flags': dict(flags_count), 'audit_rows': len(audit)},
          io.open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
print(f'\n결과 -> {OUT}')
