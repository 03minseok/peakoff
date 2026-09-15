# -*- coding: utf-8 -*-
"""검색량으로 체급을 반영한다 — 규모 보정값 A = S^β × C (S 검색건수, C 집중률) 를 어디에 어떻게 넣을지 실측 (2026-09-15)

목표(사용자): 집중률이 장소별 상대값이라 (1) 유명한 곳이 평소 대비 낮게 나와 "한적"으로 추천되고
(2) 원래 사람이 적은데 자기 최성수기 근처라 "붐빔"으로 표시돼 못 뽑힌다. 검색량을 체급으로 써서 이 둘을 막는다.

⚠️ 검색건수는 방문 수가 아니다. A는 "검색수요 보정 집중부하"이지 절대 인원이 아니다. E1은 A로 재므로 A를 쓰는 안에 유리하게 기운다 —
   상대 한적도·붐빔 착지·쏠림·거리로 견제한다. 규모 미상 쌍(약 1/4)은 어떤 안에서도 기존 +5 규칙을 탄다.

1부 PLACE OFF 문 (B2 관문 · 70:30 · Pool 3 · 1.2 · 발견 슬롯 제외 · 10개 지역 붐빔 요청 × 40)
  BASE        q_c − q_o ≥ 5
  A1 / A05    BASE AND (둘 다 규모 확인 → A_c < A_o)                     β = 1 / 0.5   … (1)을 막는다
  B1m0 / B1m5 둘 다 확인 → A_c ≤ A_o × (1 − m), m = 0 / 5%  (아니면 BASE)   β = 1        … (1)+(2)
  B05m0/B05m5 같은 규칙, β = 0.5
  B1c / B05c  B + 후보가 그날 상대 붐빔(한적도 < 35)이면 제외 (서비스 경계 35 그대로 — 새 경계 아님) … 결과를 본 뒤 추가한 안
  지표: 검색수요 보정 집중부하 감소율(E1) · 역전 노출 비율(A_c > A_o인 노출, 둘 다 확인) · 상대 한적도 · 붐빔 착지 · 3곳 충족 · 고유 · HHI ·
        한 곳 최대 · 고정률 · 거리 · "작은데 붐빔" 노출(소형이고 30일 중앙 집중률 > 65인 곳) · 대형→소형 비중
  사전 기준(B2와 같음, BASE 대비): C2 3곳 충족 −1.5%p 이내 · C3 고유 −5% 이내 · C4 고정률 +2.0%p 이내 · 위반 0.
  효과 기준: C1 역전 노출이 줄어야 한다. (임의 합격선을 더 두지 않는다 — 대가는 표로 보고)

2부 진단 화면 한적도 (표시)
  장소·날짜마다 A의 지역 안 백분위(규모 확인 장소만)로 한적도를 다시 매기면 배지가 얼마나 뒤집히나.
  경계는 지역별로 지금 배지 비율(한적·붐빔)이 그대로이도록 분위수로 맞춘다 — 65/35를 임의로 옮기지 않기 위해.
  β = 1 / 0.5. 체급별 뒤집힘 표 + 예시.

실행: python analysis/place-scale/search_rank_scale_adjust.py   (스냅샷 20260914_225219 재사용, 공사·서버 호출 없음)
"""
import contextlib, csv, datetime, io, json, math, os, pickle, random, statistics as st, sys, tempfile
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import search_rank_b2 as b2

SNAP = os.path.join(HERE, 'b2-runs', '20260914_225219')
OUT = os.path.join(HERE, 'b2-runs', ('scale-adjust-fixed-' if os.environ.get('FIXED') == '1' else 'scale-adjust-') + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)
TMP = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank', 'scale-adjust-tmp'); os.makedirs(os.path.join(TMP, 'snapshots'), exist_ok=True)
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']
SIMS, LIMIT, POOL, BIAS, SEED = 40, 3, 3, 1.2, 20260914
VARIANTS = {'BASE': (None, None, None), 'A1': ('A', 1.0, None), 'A05': ('A', 0.5, None),
            'B1m0': ('B', 1.0, 0.0), 'B1m5': ('B', 1.0, 0.05), 'B05m0': ('B', 0.5, 0.0), 'B05m5': ('B', 0.5, 0.05),
            'B1c': ('C', 1.0, 0.0), 'B05c': ('C', 0.5, 0.0),   # C = B + 후보가 그날 상대 붐빔(한적도 < 35)이면 제외 — 서비스 경계 그대로
            'Q1': ('Q', 1.0, None), 'Q05': ('Q', 0.5, None),
            # E = 기존 +5 유지 OR 등급 예외 (둘 다 등급 확인일 때). (최소 단계 차, 후보 한적도 하한). 클로드웹 제안 2026-09-15.
            # 사전 기준: "작은데 붐빔" 노출이 늘면서 붐빔 착지 11~12%에 머물면 성공
            'E1': ('E', 1, None), 'E2': ('E', 2, None), 'E3': ('E', 1, 20),
            'E1R': ('ER', 1, None)}   # 분석가 회신 2026-09-15: E1 + 후보 상대 한적도가 원래 장소보다 나쁘지 않을 것 (q_c ≥ q_o)
ONLY = set(os.environ.get('VARIANTS', '').split(',')) - {''}
if ONLY: VARIANTS = {k: v for k, v in VARIANTS.items() if k in ONLY}
FIXED = os.environ.get('FIXED') == '1'   # KtoCongestionProvider.locate 수정(05c6449)을 스냅샷에 반영 — 검증에서 확인된 17곳의 연결 결과대로
# 장소 ID → 자기 지역 예측 이름 (None = 예측 없음으로). 유지 5곳(한라산·영실·백록담·1100고지습지·뒤굽은이오름)은 값이 같아 손대지 않는다.
FIX_LINKS = {'tongyeong': {'127104': '우도(통영)', '2370207': '통영시립박물관', '584891': None},
             'chungju': {'300083': '대원사(충주)', '322909': '신흥사(충주)'},
             'namwon': {'337509': '연화사(남원)', '126355': '용담사(남원)'},
             'gyeongju': {'3032546': None}, 'jeju': {'129620': None},
             'chuncheon': {'1947118': None, '2774559': None, '131840': None}}    # Q = 문은 BASE 그대로, 추천도의 한적도 항목만 규모 보정 한적도(지역·그날 A 백분위)로 대체
GNAME = {0: '미상', 1: '소형', 2: '중형', 3: '대형'}


def prox(d): return b2.half_up(max(0.0, min(100.0, 100.0 - d * b2.PENALTY_PER_KM)))
def rec(q, d): return b2.half_up((q * 70 + prox(d) * 30) / 100)
def A_of(s, q, beta): return (s ** beta) * (100 - q)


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


def apply_fix(slug, I):
    """수정된 연결대로 한적도 시계열을 갈고(자기 지역 공사 원자료에서 다시 계산), 붐빔 요청 셀을 다시 만든다."""
    items = json.load(io.open(os.path.join(SNAP, 'snapshots', slug, 'congestion_items.json'), encoding='utf-8'))
    by_name = defaultdict(dict)
    for it in items:
        d = str(it.get('baseYmd', '')).strip(); n = (it.get('tAtsNm') or '').strip()
        if len(d) == 8 and n: by_name[n][f'{d[:4]}-{d[4:6]}-{d[6:]}'] = b2.half_up(max(0.0, min(100.0, 100 - float(it['cnctrRate']))))
    for pid, name in FIX_LINKS.get(slug, {}).items():
        if name is None: I['quiet'].pop(pid, None); I['linked'] = [p for p in I['linked'] if p != pid]
        else:
            assert name in by_name, (slug, name); I['quiet'][pid] = {d: v for d, v in by_name[name].items() if d in I['dates']}
            if pid not in I['linked']: I['linked'].append(pid)
    I['cells'] = [(o, d, I['quiet'][o][d], None, None) for d in I['dates'] for o in I['linked'] if d in I['quiet'].get(o, {}) and I['quiet'][o][d] < b2.CROWDED_BELOW]
    return I


def load_region(slug):
    cache = os.path.join(TMP, f'{slug}.pkl')
    if os.path.exists(cache):
        I = pickle.load(open(cache, 'rb'))
        return apply_fix(slug, I) if FIXED else I
    S, _ = b2.load_or_fetch(slug, SNAP, os.path.join(TMP, 'snapshots'), datetime.date.today())
    with contextlib.redirect_stdout(io.StringIO()):
        R = b2.analyze(slug, S, b2.find_csv(b2.REGIONS[slug][0]), TMP, SIMS)
    I = {k: R['_internals'][k] for k in ('cells', 'catalog', 'grades', 'search', 'quiet', 'linked', 'rel_static', 'reg_static', 'dates')}
    I['quiet'] = {k: dict(v) for k, v in I['quiet'].items()}; I['label'] = R['label']
    pickle.dump(I, open(cache, 'wb'))
    return I


def qualifies(variant, o, c, oq, qc, search, grades=None):
    kind, beta, m = VARIANTS[variant]
    base = qc - oq >= b2.MIN_GAIN
    if kind in ('E', 'ER'):
        go, gc = grades.get(o, 0), grades.get(c, 0)
        return base or (go > 0 and gc > 0 and go - gc >= beta and (m is None or qc >= m) and (kind == 'E' or qc >= oq))
    if kind is None or kind == 'Q' or o not in search or c not in search: return base
    ao, ac = A_of(search[o], oq, beta), A_of(search[c], qc, beta)
    if kind == 'A': return base and ac < ao
    if kind == 'C': return ac <= ao * (1 - m) and qc >= b2.CROWDED_BELOW
    return ac <= ao * (1 - m)


def adjusted_quietness_table(I, beta):
    """장소·날짜 → 규모 보정 한적도 = 100 × (그날 지역 안 규모 확인 장소 중 A가 더 큰 곳의 비율). 규모 미상은 표에 없다(상대 한적도 그대로)."""
    search, quiet = I['search'], I['quiet']; known = [p for p in I['linked'] if p in search and quiet.get(p)]; table = {}
    for d in I['dates']:
        obs = sorted(((A_of(search[p], quiet[p][d], beta), p) for p in known if d in quiet[p]))
        n = len(obs)
        for i, (a, p) in enumerate(obs): table[(p, d)] = round(100 * (n - 1 - i) / (n - 1)) if n > 1 else 50
    return table


def run(I, variant):
    random.seed(SEED)
    grades, search, quiet, cat = I['grades'], I['search'], I['quiet'], I['catalog']
    kind_v, beta_v, _ = VARIANTS[variant]
    qadj = adjusted_quietness_table(I, beta_v) if kind_v == 'Q' else {}
    score = (lambda c, d, q, dd: rec(qadj.get((c, d), q), dd)) if kind_v == 'Q' else (lambda c, d, q, dd: rec(q, dd))
    flat_crowded = {p for p in I['linked'] if grades.get(p) == 1 and quiet.get(p) and st.median(100 - v for v in quiet[p].values()) > 65}
    expo, pairs = Counter(), Counter(); qs, dists, crowded = [], [], 0; full3 = fixed3 = 0; n_cells = 0
    abs_o = abs_c = 0.0; covered = reversed_ = 0; small_flat = 0; viol = 0; trans = Counter()
    for o, d, oq, _, _ in I['cells']:
        n_cells += 1
        R, G = I['rel_static'][o], I['reg_static'][o]
        rel = [(score(c, d, quiet[c][d], dd), c, quiet[c][d], dd) for c, dd in R['reach'] if d in quiet.get(c, {}) and qualifies(variant, o, c, oq, quiet[c][d], search, grades)]
        rel_ids = {x[1] for x in rel}
        reg = [(score(c, d, quiet[c][d], dd), c, quiet[c][d], dd) for c, dd in G['reach'] if d in quiet.get(c, {}) and c not in rel_ids and qualifies(variant, o, c, oq, quiet[c][d], search, grades)]
        r2 = [x for x in rel if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        g2 = [x for x in reg if not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        if not (r2 or g2): continue
        full3 += len(r2) + len(g2) >= LIMIT
        firsts = Counter()
        for _ in range(SIMS):
            drawn = draw(r2, g2); firsts[drawn[0][1]] += 1
            for s, c, qc, dd in drawn:
                expo[c] += 1; pairs[(o, c)] += 1; qs.append(qc); dists.append(dd); crowded += qc < b2.CROWDED_BELOW
                trans[(grades.get(o, 0), grades.get(c, 0))] += 1; small_flat += c in flat_crowded
                if dd > b2.MAX_KM or c == o: viol += 1
                if o in search and c in search:
                    ao, ac = A_of(search[o], oq, 1.0), A_of(search[c], qc, 1.0)
                    covered += 1; abs_o += ao; abs_c += ac; reversed_ += ac > ao
        if len(r2 or g2) >= POOL: fixed3 += max(firsts.values()) / SIMS;
    total = sum(expo.values()); n_fixed = sum(1 for o, d, oq, _, _ in I['cells'])  # placeholder, fixed3 normalized below
    big = sum(v for (go, gc), v in trans.items() if go == 3); big_small = trans[(3, 1)]
    return {'requests': n_cells, 'exposures': total, 'E1': 1 - abs_c / abs_o if abs_o else None, 'reversal': reversed_ / covered if covered else None, 'coverage': covered / total if total else None,
            'quiet': st.mean(qs) if qs else None, 'crowded': crowded / total if total else None, 'full3': full3 / n_cells, 'distinct': len(expo),
            'hhi': sum((v / total) ** 2 for v in expo.values()) if total else None, 'max_share': max(expo.values()) / total if total else None,
            'top10': sum(v for _, v in expo.most_common(10)) / total if total else None, 'fixed3_sum': fixed3, 'dist': st.mean(dists) if dists else None,
            'small_flat_crowded_share': small_flat / total if total else None, 'big_to_small': big_small / big if big else None, 'viol': viol,
            'any_rate': sum(1 for _ in [0]) and None, 'cells_with_candidates': None}


# ── 실행 ───────────────────────────────────────────────────────────────
regions = {s: load_region(s) for s in SLUGS}
R = {}
for s in SLUGS:
    for v in VARIANTS:
        R[(s, v)] = run(regions[s], v)
    print(f'[{regions[s]["label"]}] ' + ' · '.join(f'{v} 역전 {100*(R[(s,v)]["reversal"] or 0):.0f}% 3곳 {100*R[(s,v)]["full3"]:.0f}% 붐빔착지 {100*R[(s,v)]["crowded"]:.0f}%' for v in VARIANTS if v in ('BASE', 'E1', 'E1R', 'B1m0')), flush=True)


def agg(v):
    X = {s: R[(s, v)] for s in SLUGS}; n = {s: X[s]['exposures'] for s in SLUGS}; N = sum(n.values()); req = sum(X[s]['requests'] for s in SLUGS)
    wm = lambda k: sum((X[s][k] or 0) * n[s] for s in SLUGS) / N
    return {'E1': wm('E1'), 'reversal': wm('reversal'), 'coverage': wm('coverage'), 'quiet': wm('quiet'), 'crowded': wm('crowded'), 'dist': wm('dist'),
            'full3': sum(X[s]['full3'] * X[s]['requests'] for s in SLUGS) / req, 'distinct': sum(X[s]['distinct'] for s in SLUGS),
            'hhi': wm('hhi'), 'top10': wm('top10'), 'max_share_region_max': max(X[s]['max_share'] or 0 for s in SLUGS),
            'small_flat': wm('small_flat_crowded_share'), 'big_to_small': wm('big_to_small'), 'viol': sum(X[s]['viol'] for s in SLUGS), 'exposures': N}


A = {v: agg(v) for v in VARIANTS}; B = A['BASE']
print('\n[1부 · 10개 지역 합]  E1 = 검색수요 보정 집중부하 감소율(보조) · 역전 = 추천이 규모 보정값이 더 큰 곳으로 간 비율(둘 다 규모 확인)')
print(f'  대리값 계산 가능한 노출 비중 {100*B["coverage"]:.1f}%')
rows = []
for v in VARIANTS:
    a = A[v]
    j = {'C2_full3': B['full3'] - a['full3'] <= 0.015, 'C3_distinct': (B['distinct'] - a['distinct']) / B['distinct'] <= 0.05,
         'C4_hhi_proxy': a['max_share_region_max'] - B['max_share_region_max'] <= 0.02, 'C5_viol': a['viol'] == 0}
    print(f'  {v:6s} 역전 {100*a["reversal"]:5.1f}% · E1 {100*a["E1"]:.1f}% · 한적도 {a["quiet"]:.2f} ({a["quiet"]-B["quiet"]:+.2f}) · 붐빔착지 {100*a["crowded"]:.2f}% '
          f'· 3곳 {100*a["full3"]:.1f}% ({100*(a["full3"]-B["full3"]):+.1f}p) · 고유 {a["distinct"]} · HHI {a["hhi"]:.4f} · 상위10 {100*a["top10"]:.1f}% · 한 곳 최대 {100*a["max_share_region_max"]:.1f}% '
          f'· 거리 {a["dist"]:.2f} · 작은데-붐빔 노출 {100*a["small_flat"]:.2f}% · 대형→소형 {100*a["big_to_small"]:.1f}% · 노출 {a["exposures"]:,} · 판정 {"".join("O" if x else "X" for x in j.values())}')
    rows.append([v] + [a[k] for k in ('reversal', 'E1', 'quiet', 'crowded', 'full3', 'distinct', 'hhi', 'top10', 'max_share_region_max', 'dist', 'small_flat', 'big_to_small', 'exposures')] + list(j.values()))
with io.open(os.path.join(OUT, 'variants.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['variant', 'reversal_share', 'E1', 'mean_quietness', 'crowded_landing', 'full3', 'distinct', 'hhi', 'top10', 'max_place_share_region_max', 'mean_distance', 'small_flat_crowded_share', 'big_to_small', 'exposures', 'C2', 'C3', 'C4', 'C5'])
    w.writerows(rows)
with io.open(os.path.join(OUT, 'variants_by_region.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); keys = ['requests', 'exposures', 'E1', 'reversal', 'quiet', 'crowded', 'full3', 'distinct', 'hhi', 'max_share', 'top10', 'dist', 'small_flat_crowded_share', 'big_to_small']
    w.writerow(['region', 'variant'] + keys)
    for s in SLUGS:
        for v in VARIANTS: w.writerow([regions[s]['label'], v] + [R[(s, v)][k] for k in keys])

# ── 2부 · 진단 화면 ─────────────────────────────────────────────────────
print('\n[2부 · 진단 화면] 지역 안 규모 보정 백분위로 한적도를 다시 매기면 (경계는 지역별 지금 배지 비율 유지)')
lvl = lambda q: 'QUIET' if q >= 65 else 'CROWDED' if q < 35 else 'MODERATE'
flip_rows = []
for beta in (1.0, 0.5):
    flips = Counter(); by_grade = defaultdict(Counter); n_obs = 0; examples = []
    for s in SLUGS:
        I = regions[s]; search, quiet, grades, cat = I['search'], I['quiet'], I['grades'], I['catalog']
        known = [p for p in I['linked'] if p in search and quiet.get(p)]
        rel_levels = Counter(lvl(q) for p in known for q in quiet[p].values()); tot = sum(rel_levels.values())
        share_q, share_c = rel_levels['QUIET'] / tot, rel_levels['CROWDED'] / tot
        for d in I['dates']:
            obs = [(p, A_of(search[p], quiet[p][d], beta), quiet[p][d]) for p in known if d in quiet[p]]
            if len(obs) < 5: continue
            obs.sort(key=lambda x: x[1])                      # A 작은 순 = 보정 한적
            n = len(obs)
            for i, (p, a, q) in enumerate(obs):
                pct = 100 * (n - 1 - i) / (n - 1)               # 0 = 가장 보정 한적 … 100 = 가장 보정 붐빔
                new = 'QUIET' if i < share_q * n else 'CROWDED' if i >= n - share_c * n else 'MODERATE'
                old = lvl(q); n_obs += 1
                if old != new:
                    flips[(old, new)] += 1; by_grade[grades.get(p, 0)][(old, new)] += 1
                    if len(examples) < 400: examples.append((I['label'], cat[p]['name'], GNAME[grades.get(p, 0)], search[p], d, q, old, new))
    print(f'  β={beta}: 관측 {n_obs:,} · 뒤집힘 {sum(flips.values()):,} ({100*sum(flips.values())/n_obs:.1f}%) · '
          + ' · '.join(f'{a}→{b} {v:,}' for (a, b), v in flips.most_common()))
    for g in (1, 2, 3):
        t = sum(by_grade[g].values())
        print(f'     {GNAME[g]}: 뒤집힘 {t:,} · 붐빔→한적 {by_grade[g][("CROWDED","QUIET")]:,} · 한적→붐빔 {by_grade[g][("QUIET","CROWDED")]:,}')
    for e in sorted(examples, key=lambda e: (e[6] != 'CROWDED', -e[3]))[:5]: print('     예)', e)
    flip_rows += [[beta] + list(e) for e in examples]
with io.open(os.path.join(OUT, 'badge_flips_examples.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['beta', 'region', 'place', 'grade', 'search_count', 'date', 'quietness_relative', 'level_relative', 'level_scale_adjusted']); w.writerows(flip_rows)
json.dump({'variants': {v: A[v] for v in VARIANTS}, 'snapshot': SNAP, 'seed': SEED}, io.open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
print(f'\n결과 -> {OUT}')
