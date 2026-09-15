# -*- coding: utf-8 -*-
"""지역 연결 수정(05c6449) 회귀 확인 — 분석가 회신 4절 (2026-09-15)

수정 전 스냅샷(20260914_225219)에 수정된 연결 결과(검증된 17곳)를 덮어쓰고, 지금 서비스 구조(B2 · 70:30 · +5 · 2+1 W1)의 수치를 다시 잰다.
비교 대상: 6절(B2, 20260914_234313) · 10~11절(2+1 W1). 공사·서버 호출 없음.

확인 항목: 붐빔 요청 수 · +5 통과 후보 · B2 소형→대형 노출(=0이어야) · 3곳 충족 · 고유 · 집중률 미지원 여부가 바뀐 장소 ·
          발견 후보 340곳의 변화 · W1 발견 슬롯 지표 · 17곳이 원래 장소인 요청 수 · 제주시·서귀포 교차 5곳
실행: python analysis/place-scale/regression_locate_fix.py
"""
import datetime, io, json, os, pickle, random, re, statistics as st, sys, tempfile
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import search_rank_b2 as b2

SNAP = os.path.join(HERE, 'b2-runs', '20260914_225219')
OUT = os.path.join(HERE, 'b2-runs', 'regression-locate-' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)
ADJ = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank', 'scale-adjust-tmp')   # rel_static·reg_static 포함
DISC = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank', 'discovery-tmp')     # status·search_all 포함
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']
SIMS, LIMIT, POOL, BIAS, SEED, DISC_SEED = 40, 3, 3, 1.2, 20260914, 20260915
EXCLUDED_C1 = {'FD', 'AC', 'EV'}; FACILITY_NAME = re.compile(r'주차장|화장실|안내소|안내센터|매표소|휴게소')
FIX_LINKS = {'tongyeong': {'127104': '우도(통영)', '2370207': '통영시립박물관', '584891': None},
             'chungju': {'300083': '대원사(충주)', '322909': '신흥사(충주)'},
             'namwon': {'337509': '연화사(남원)', '126355': '용담사(남원)'},
             'gyeongju': {'3032546': None}, 'jeju': {'129620': None},
             'chuncheon': {'1947118': None, '2774559': None, '131840': None}}
KEPT_JEJU = {'seogwipo': ['127635', '126469', '264590', '1861656'], 'jeju': ['1890872']}
AFFECTED = {s: set(v) for s, v in FIX_LINKS.items()}


def prox(d): return b2.half_up(max(0.0, min(100.0, 100.0 - d * b2.PENALTY_PER_KM)))
def rec(q, d): return b2.half_up((q * 70 + prox(d) * 30) / 100)


def pick(pool, rng=random):
    top = sorted(pool, key=lambda x: -x[0])[:POOL]; weights = [max(x[0], 1) ** BIAS for x in top]; roll = rng.random() * sum(weights)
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
    ordered = sorted(pool, key=lambda x: (-prox(x[1]), x[0]))[:POOL]; weights = [max(prox(x[1]), 1) ** BIAS for x in ordered]; roll = rng.random() * sum(weights)
    for x, w in zip(ordered, weights):
        roll -= w
        if roll <= 0: return x
    return ordered[-1]


def load(slug, fixed):
    A = pickle.load(open(os.path.join(ADJ, f'{slug}.pkl'), 'rb')); D = pickle.load(open(os.path.join(DISC, f'{slug}.pkl'), 'rb'))
    I = {'cat': A['catalog'], 'grades': A['grades'], 'search': A['search'], 'search_all': D['search_all'], 'quiet': {k: dict(v) for k, v in A['quiet'].items()},
         'linked': list(A['linked']), 'status': dict(D['status']), 'rel': A['rel_static'], 'reg': A['reg_static'], 'dates': A['dates'], 'mid': D['grade_info'].get('mid_cut'), 'label': A['label']}
    if fixed:
        by_name = defaultdict(dict)
        for it in json.load(io.open(os.path.join(SNAP, 'snapshots', slug, 'congestion_items.json'), encoding='utf-8')):
            d = str(it.get('baseYmd', '')).strip(); n = (it.get('tAtsNm') or '').strip()
            if len(d) == 8 and n: by_name[n][f'{d[:4]}-{d[4:6]}-{d[6:]}'] = b2.half_up(max(0.0, min(100.0, 100 - float(it['cnctrRate']))))
        for pid, name in FIX_LINKS.get(slug, {}).items():
            if name is None: I['quiet'].pop(pid, None); I['linked'] = [p for p in I['linked'] if p != pid]; I['status'][pid] = 'not_linked'
            else: I['quiet'][pid] = {d: v for d, v in by_name[name].items() if d in I['dates']}; I['status'][pid] = 'linked'
    I['cells'] = [(o, d, I['quiet'][o][d]) for d in I['dates'] for o in I['linked'] if d in I['quiet'].get(o, {}) and I['quiet'][o][d] < b2.CROWDED_BELOW]
    eligible = {p for p, x in I['cat'].items() if x['c1'] not in EXCLUDED_C1 and not (x['c1'] == 'VE' and x['c2'] in b2.VE_NOT_TOURABLE) and not FACILITY_NAME.search(x['name'])}
    I['disc'] = {p for p in eligible if p in I['search_all'] and I['mid'] is not None and I['search_all'][p] < I['mid'] and I['status'].get(p) != 'linked'}
    return I


def measure(I):
    random.seed(SEED); rng = random.Random(DISC_SEED)
    grades, quiet, cat = I['grades'], I['quiet'], I['cat']
    reach = {}
    for o in {c[0] for c in I['cells']}:
        oc = cat[o]
        reach[o] = [(c, b2.km(oc['xy'], cat[c]['xy'])) for c in I['disc'] if c != o and cat[c]['name'] != oc['name'] and b2.compatible(oc, cat[c])]
        reach[o] = [(c, d) for c, d in reach[o] if d <= b2.MAX_KM]
    m = Counter(); expo_base, expo_new, disc_expo = Counter(), Counter(), Counter(); pairs = Counter(); affected_req = 0
    for o, d, oq in I['cells']:
        R, G = I['rel'][o], I['reg'][o]
        rel = [(rec(quiet[c][d], dd), c, quiet[c][d], dd) for c, dd in R['reach'] if d in quiet.get(c, {}) and quiet[c][d] - oq >= b2.MIN_GAIN]
        rel_ids = {x[1] for x in rel}
        reg = [(rec(quiet[c][d], dd), c, quiet[c][d], dd) for c, dd in G['reach'] if d in quiet.get(c, {}) and c not in rel_ids and quiet[c][d] - oq >= b2.MIN_GAIN]
        m['requests'] += 1; m['qualified'] += len(rel) + len(reg); affected_req += o in AFFECTED.get(I['slug'], set())
        r2 = [x for x in rel if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]; g2 = [x for x in reg if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        m['blocked'] += len(rel) + len(reg) - len(r2) - len(g2)
        if not (r2 or g2): m['no_candidate'] += 1; continue
        m['full3'] += len(r2) + len(g2) >= LIMIT; m['with'] += 1
        for _ in range(SIMS):
            drawn = draw(r2, g2)
            for x in drawn:
                expo_base[x[1]] += 1; pairs[(o, x[1])] += 1
                m['s2l'] += grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3
            ids12 = {x[1] for x in drawn[:2]}
            for x in drawn[:2]: expo_new[x[1]] += 1
            pool = [x for x in reach[o] if x[0] not in ids12]
            if pool:
                c, dd = choose(pool, rng); disc_expo[c] += 1; expo_new[c] += 1; m['disc'] += 1
            elif len(drawn) >= 3: expo_new[drawn[2][1]] += 1
    tb, tn, td = sum(expo_base.values()), sum(expo_new.values()), sum(disc_expo.values())
    hhi = lambda cnt, tot: sum((v / tot) ** 2 for v in cnt.values()) if tot else 0
    return {'requests': m['requests'], 'qualified': m['qualified'], 'b2_blocked': m['blocked'], 's2l_exposures': m['s2l'], 'no_candidate': m['no_candidate'],
            'full3': m['full3'] / m['requests'], 'distinct_base': len(expo_base), 'hhi_base': hhi(expo_base, tb),
            'disc_candidates': len(I['disc']), 'disc_rate': m['disc'] / (m['with'] * SIMS) if m['with'] else 0, 'distinct_new': len(expo_new), 'new_places': len(set(expo_new) - set(expo_base)),
            'hhi_new': hhi(expo_new, tn), 'hhi_disc': hhi(disc_expo, td), 'max_disc': max(disc_expo.values()) / td if td else 0, 'affected_origin_requests': affected_req, 'linked': len(I['linked'])}


rows = []; tot = {False: Counter(), True: Counter()}
for slug in SLUGS:
    res = {}
    for fixed in (False, True):
        I = load(slug, fixed); I['slug'] = slug; res[fixed] = measure(I)
        for k, v in res[fixed].items():
            if isinstance(v, (int, float)) and k not in ('full3', 'disc_rate', 'hhi_base', 'hhi_new', 'hhi_disc', 'max_disc'): tot[fixed][k] += v
        tot[fixed]['full3_w'] += res[fixed]['full3'] * res[fixed]['requests']; tot[fixed]['disc_w'] += res[fixed]['disc_rate'] * res[fixed]['requests']
    a, b = res[False], res[True]
    changed = {k: (a[k], b[k]) for k in a if a[k] != b[k]}
    print(f'{I["label"]:5s} 붐빔 요청 {a["requests"]}→{b["requests"]} · 이어진 장소 {a["linked"]}→{b["linked"]} · +5 후보 {a["qualified"]}→{b["qualified"]} · B2 차단 {a["b2_blocked"]}→{b["b2_blocked"]} · 소형→대형 노출 {a["s2l_exposures"]}→{b["s2l_exposures"]} '
          f'· 3곳 {100*a["full3"]:.1f}→{100*b["full3"]:.1f}% · 발견 후보 {a["disc_candidates"]}→{b["disc_candidates"]} · 발견 슬롯 {100*a["disc_rate"]:.1f}→{100*b["disc_rate"]:.1f}% · 새 장소 {a["new_places"]}→{b["new_places"]} · 17곳이 원래 장소인 요청 {a["affected_origin_requests"]}→{b["affected_origin_requests"]}')
    rows.append([I['label']] + [f'{a[k]}→{b[k]}' for k in a])
A, B = tot[False], tot[True]
print(f'\n[합] 붐빔 요청 {A["requests"]}→{B["requests"]} · 이어진 장소 {A["linked"]}→{B["linked"]} · +5 후보 {A["qualified"]}→{B["qualified"]} · B2 차단 {A["b2_blocked"]}→{B["b2_blocked"]} · 소형→대형 노출 {A["s2l_exposures"]}→{B["s2l_exposures"]}')
print(f'    3곳 충족 {100*A["full3_w"]/A["requests"]:.2f}→{100*B["full3_w"]/B["requests"]:.2f}% · 고유(기존) {A["distinct_base"]}→{B["distinct_base"]} · 발견 후보 {A["disc_candidates"]}→{B["disc_candidates"]} · 발견 슬롯 {100*A["disc_w"]/A["requests"]:.1f}→{100*B["disc_w"]/B["requests"]:.1f}% · 고유(2+1) {A["distinct_new"]}→{B["distinct_new"]} · 새 장소 {A["new_places"]}→{B["new_places"]} · 17곳이 원래 장소인 요청 {A["affected_origin_requests"]}→{B["affected_origin_requests"]}')
# 제주시·서귀포 교차 5곳 — 값 유지 확인
for slug, ids in KEPT_JEJU.items():
    I0, I1 = load(slug, False), load(slug, True)
    print(f'  {slug} 유지 5곳 시계열 동일:', all(I0['quiet'].get(p) == I1['quiet'].get(p) for p in ids))
# 수정으로 발견 후보가 된 곳
for slug in FIX_LINKS:
    I0, I1 = load(slug, False), load(slug, True)
    new = I1['disc'] - I0['disc']
    if new: print(f'  {slug} 새 발견 후보:', [(p, I1['cat'][p]['name'], I1['search_all'].get(p)) for p in new])
json.dump({'before': dict(A), 'after': dict(B)}, io.open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'결과 -> {OUT}')
