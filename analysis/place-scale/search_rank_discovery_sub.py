# -*- coding: utf-8 -*-
"""발견 후보 340곳 — 원래 장소의 부속 시설 의심 (분석가 요청 2026-09-15 · 측정 3)

측정 1·2·4는 돌릴 것이 없다: 발견 후보 340곳은 처음부터 국문 관광정보 카탈로그(areaBasedList2) 장소다
(데이터랩 행 → PlaceNameMatcher → 카탈로그 contentId). 매칭률 100%, "카탈로그 한정" 조건은 아무것도 바꾸지 않는다.

여기서 재는 것 (W1 · 근접도 WEIGHTED3 · 10절과 같은 스냅샷·seed)
  발견 후보 c가 원래 장소 o의 자리에서 적격 후보로 등장한 (o, c) 쌍마다
    (a) 이름 포함: 정규화한 한쪽 이름이 다른 쪽에 들어 있다 (2자 이상)
    (b) 좌표 근접: 직선거리 ≤ 500m
  그리고 그 쌍이 W1에서 실제로 발견 슬롯에 몇 번 노출됐는가.
  자동 제외하지 않는다 — 목록과 건수만 낸다.

실행: python analysis/place-scale/search_rank_discovery_sub.py  (search_rank_discovery.py 캐시 필요)
"""
import csv, datetime, io, json, os, pickle, random, re, sys, tempfile
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import search_rank_b2 as b2

OUT = os.path.join(HERE, 'b2-runs', 'discovery-sub-' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)
CACHE = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank', 'discovery-tmp')
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']
SIMS, LIMIT, POOL, BIAS, SEED, DISC_SEED = 40, 3, 3, 1.2, 20260914, 20260915
EXCLUDED_C1 = {'FD', 'AC', 'EV'}
FACILITY_NAME = re.compile(r'주차장|화장실|안내소|안내센터|매표소|휴게소')
NEAR_KM = 0.5


def norm(n): return re.sub(r'\s+|\(.*?\)|\[.*?\]|[·/,.\-]', '', n).lower()
def prox(d): return b2.half_up(max(0.0, min(100.0, 100.0 - d * b2.PENALTY_PER_KM)))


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


def choose(pool, rng):
    ordered = sorted(pool, key=lambda x: (-prox(x[1]), x[0]))[:POOL]
    weights = [max(prox(x[1]), 1) ** BIAS for x in ordered]
    roll = rng.random() * sum(weights)
    for x, w in zip(ordered, weights):
        roll -= w
        if roll <= 0: return x
    return ordered[-1]


rows, tot = [], Counter()
for slug in SLUGS:
    I = pickle.load(open(os.path.join(CACHE, f'{slug}.pkl'), 'rb'))
    cat, status, sa, grades = I['catalog'], I['status'], I['search_all'], I['grades']
    eligible = {p for p, x in cat.items() if x['c1'] not in EXCLUDED_C1 and not (x['c1'] == 'VE' and x['c2'] in b2.VE_NOT_TOURABLE) and not FACILITY_NAME.search(x['name'])}
    mid = I['grade_info'].get('mid_cut')
    disc = {p for p in eligible if p in sa and mid is not None and sa[p] < mid and status.get(p) != 'linked'}
    reach = {}
    for o in {c[0] for c in I['cells']}:
        oc = cat[o]
        reach[o] = [(c, b2.km(oc['xy'], cat[c]['xy'])) for c in disc if c != o and cat[c]['name'] != oc['name'] and b2.compatible(oc, cat[c])]
        reach[o] = [(c, d) for c, d in reach[o] if d <= b2.MAX_KM]
    random.seed(SEED); rng = random.Random(DISC_SEED)
    appear, expo = Counter(), Counter()
    for o, d, oq, rel, reg in I['cells']:
        r2 = [x for x in rel if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        g2 = [x for x in reg if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        if not (r2 or g2): continue
        for c, _ in reach[o]: appear[(o, c)] += 1
        for _ in range(SIMS):
            drawn = draw(r2, g2); ids12 = {x[1] for x in drawn[:2]}
            pool = [x for x in reach[o] if x[0] not in ids12]
            if pool:
                c, dd = choose(pool, rng); expo[(o, c)] += 1
    all_expo = sum(expo.values())
    for (o, c), n in appear.items():
        no, nc = norm(cat[o]['name']), norm(cat[c]['name'])
        contains = len(no) >= 2 and len(nc) >= 2 and (no in nc or nc in no)
        km = b2.km(cat[o]['xy'], cat[c]['xy'])
        if not contains and km > NEAR_KM: continue
        rows.append([I['label'], o, cat[o]['name'], c, cat[c]['name'], f"{cat[c]['c1']}/{cat[c]['c2']}", sa.get(c), round(km * 1000), contains, km <= NEAR_KM, n, expo.get((o, c), 0)])
    flagged_pairs = [r for r in rows if r[0] == I['label']]
    fe = sum(r[11] for r in flagged_pairs)
    tot['pairs'] += len(appear); tot['flag_pairs'] += len(flagged_pairs); tot['expo'] += all_expo; tot['flag_expo'] += fe
    tot['flag_places'] += len({r[3] for r in flagged_pairs})
    print(f'{I["label"]:5s} 적격 (원래,후보) 쌍 {len(appear):5d} · 의심 쌍 {len(flagged_pairs):3d} (이름 {sum(r[8] for r in flagged_pairs)} · 500m {sum(r[9] for r in flagged_pairs)}) · 의심 후보 장소 {len({r[3] for r in flagged_pairs})} · 발견 노출 {all_expo} 중 의심 쌍 노출 {fe} ({100*fe/max(all_expo,1):.1f}%)')

rows.sort(key=lambda r: -r[11])
with io.open(os.path.join(OUT, 'sub_facility_suspects.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f)
    w.writerow(['region', 'origin_id', 'origin_name', 'candidate_id', 'candidate_name', 'candidate_category', 'candidate_search', 'distance_m', 'name_contains', 'within_500m', 'eligible_requests', 'discovery_exposures_W1'])
    w.writerows(rows)
print(f'\n합계 의심 쌍 {tot["flag_pairs"]}/{tot["pairs"]} · 의심 후보 장소 {tot["flag_places"]} · 의심 쌍 노출 {tot["flag_expo"]}/{tot["expo"]} ({100*tot["flag_expo"]/tot["expo"]:.2f}%)')
print('노출 상위 15 의심 쌍:')
for r in rows[:15]: print(f'  {r[0]} {r[2]} → {r[4]} ({r[5]} · 검색 {r[6]} · {r[7]}m · 이름{"O" if r[8] else "X"} · 노출 {r[11]})')
json.dump({'totals': dict(tot), 'near_km': NEAR_KM, 'rows': len(rows)}, io.open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'결과 -> {OUT}')
