# -*- coding: utf-8 -*-
"""PLACE OFF 최소 개선폭을 +5 → +10으로 올리면 무엇이 바뀌나.

⚠️ 검증용이다. 서비스는 이 파일을 읽지 않는다. 공사·서버 호출 없음.
   search_rank_discovery.py가 남긴 지역 캐시(%TEMP%/peakoff-search-rank/discovery-tmp/*.pkl)를 읽는다.
   그 캐시는 b2-runs/20260914_225219 스냅샷(예측 창 9/14~10/13)으로 만든 것이다.

■ 요청 칸
  지역 10곳(여수 제외)의 (장소 × 날짜) 중 원래 자리가 붐빔(한적도 < 35)인 칸 전부.
  칸마다 40번 뽑는다(서비스는 요청마다 가중 무작위라 한 번으로는 분포가 안 보인다).

■ 서비스를 그대로 흉내 낸다 (2026-09-17 코드 기준)
  · 후보: 연관·지역 두 출처, 분류 호환, 15km, 그날 예측 있음, 규모 역전(B2 · 소형→대형) 제외   ← 캐시에 이미 걸러져 있다
  · 개선폭: 후보 한적도 − 원래 자리 한적도 ≥ G   ← 여기만 G = 5 / 10 으로 바꾼다
      캐시의 후보 목록은 +5로 걸러진 것이라, +10은 그 목록을 한 번 더 거르면 정확히 같다
      (같은 후보는 두 출처에서 같은 한적도를 갖는다 — 연관에서 떨어진 후보는 지역에서도 떨어진다)
  · 뽑기: 출처마다 1자리 보장 + 남은 자리 경합, Pool 3 · bias 1.2, 3장, 재정렬 없음
  · 발견 슬롯(2+1, W1): 대안이 1곳 이상일 때만. 발견 표에 있고 · 그날 예측이 없고 · 분류 호환 · 15km ·
    대안 앞 두 장과 겹치지 않는 후보가 1곳 이상이면 근접도 가중으로 하나 → 3번 자리를 대신한다
    ⚠️ 서비스 발견은 "그날 예측이 없는" 후보만 쓴다. 분석 스크립트(search_rank_discovery_w.py)의 보조 단계
       (예측 있고 개선폭을 넘는 후보)는 서비스에 없어 뺐다 — 그래서 개선폭은 발견 카드에 "대안 0곳이면 발견도 없다"로만 닿는다
  · 난수: 대안 뽑기 seed 20260914, 발견 seed 20260915 — 기존 분석과 같다

■ 재는 것
  1. 추천이 서는 요청 비율 (빈 목록 = 대안 0곳)
  2. 요청당 카드 수 · 3장 충족률 (발견 카드 포함)
  3. 발견 카드 노출률
  4. 추천되는 서로 다른 장소 수 · 쏠림(HHI · 1위 장소 비중 · 상위 10곳 비중)
  5. 보여진 대안 카드의 개선폭 분포 — +10이 걷어내는 카드가 어떤 것인지
  6. 원래 자리와의 거리
"""
import io, os, pickle, random, statistics as st, sys, tempfile
from collections import Counter

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'place-scale'))
import search_rank_b2 as b2   # 상수·거리·분류 호환만 쓴다(가져와도 실행되지 않는다)

CACHE = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank', 'discovery-tmp')
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']
SIMS, LIMIT, POOL, BIAS, SEED, DISC_SEED = 40, 3, 3, 1.2, 20260914, 20260915
EXCLUDED_C1 = {'FD', 'AC', 'EV'}
GAINS = (5, 10)


def prox(d):
    return b2.half_up(max(0.0, min(100.0, 100.0 - d * b2.PENALTY_PER_KM)))


def pick(pool):                                                   # WeightedPicker.pick
    top = sorted(pool, key=lambda x: -x[0])[:POOL]
    weights = [max(x[0], 1) ** BIAS for x in top]
    roll = random.random() * sum(weights)
    for x, w in zip(top, weights):
        roll -= w
        if roll <= 0:
            return x
    return top[-1]


def draw(rel, reg):                                               # KtoRecommendationProvider.findAlternatives
    drawn = []
    for pool in (rel, reg):
        if pool and len(drawn) < LIMIT:
            drawn.append(pick(pool))
    rest = [x for x in rel + reg if x not in drawn]
    while len(drawn) < LIMIT and rest:
        p = pick(rest)
        drawn.append(p)
        rest.remove(p)
    return drawn


def choose(pool, rng):                                            # 발견 — 근접도 가중
    ordered = sorted(pool, key=lambda x: (-prox(x[1]), x[0]))[:POOL]
    weights = [max(prox(x[1]), 1) ** BIAS for x in ordered]
    roll = rng.random() * sum(weights)
    for x, w in zip(ordered, weights):
        roll -= w
        if roll <= 0:
            return x
    return ordered[-1]


def load(slug):
    I = pickle.load(open(os.path.join(CACHE, f'{slug}.pkl'), 'rb'))
    cat, sa = I['catalog'], I['search_all']
    eligible = {p for p, x in cat.items() if x['c1'] not in EXCLUDED_C1 and not (x['c1'] == 'VE' and x['c2'] in b2.VE_NOT_TOURABLE)}
    mid = I['grade_info'].get('mid_cut')
    small = {p for p in eligible if p in sa and mid is not None and sa[p] < mid}      # 발견 표 = 지역 안 중형 하한 미만
    reach = {}
    # 붐빔 자리였던 장소만이 아니라 예측이 이어진 장소 전부 — 보강(보통 자리)에서도 발견 후보를 찾아야 한다
    for o in {c[0] for c in I['cells']} | set(I['linked']):
        oc = cat[o]
        reach[o] = [(c, b2.km(oc['xy'], cat[c]['xy'])) for c in small
                    if c != o and cat[c]['name'] != oc['name'] and b2.compatible(oc, cat[c])]
        reach[o] = [(c, d) for c, d in reach[o] if d <= b2.MAX_KM]
    I['disc_reach'] = reach
    return I


def run(I, gain):
    random.seed(SEED)
    rng = random.Random(DISC_SEED)
    grades, status = I['grades'], I['status']
    m = Counter()
    expo, alt_gain, alt_dist, cards = Counter(), [], [], []
    for o, d, oq, rel, reg in I['cells']:
        m['cells'] += 1
        keep = lambda x: x[2] - oq >= gain and not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)
        r2 = [x for x in rel if keep(x)]
        g2 = [x for x in reg if keep(x)]
        if not (r2 or g2):
            m['empty'] += 1
            continue
        m['recommended'] += 1
        disc_pool_all = [(c, dd) for c, dd in I['disc_reach'][o] if status.get(c) != 'linked']
        for _ in range(SIMS):
            drawn = draw(r2, g2)
            ids12 = {x[1] for x in drawn[:2]}
            pool = [x for x in disc_pool_all if x[0] not in ids12]
            if pool:
                c, dd = choose(pool, rng)
                shown = drawn[:2]
                m['disc'] += 1
                expo[c] += 1
                n = len(shown) + 1
            else:
                shown = drawn
                n = len(shown)
            for x in shown:
                expo[x[1]] += 1
                alt_gain.append(x[2] - oq)
                alt_dist.append(x[3])
            cards.append(n)
            m['full3'] += n >= 3
    return m, expo, alt_gain, alt_dist, cards


def pct(n, d):
    return f'{100 * n / d:5.1f}%' if d else '    -'


def q(xs, p):
    s = sorted(xs)
    return s[min(len(s) - 1, int(p * len(s)))] if s else None


def summarize(m, expo, alt_gain, alt_dist, cards):
    tot = sum(expo.values())
    draws = m['recommended'] * SIMS
    return {
        'cells': m['cells'], 'recommended': m['recommended'], 'empty': m['empty'],
        'rec_rate': m['recommended'] / m['cells'] if m['cells'] else 0,
        'cards_per_request': sum(cards) / (m['cells'] * SIMS) if m['cells'] else 0,     # 빈 목록 요청은 0장
        'cards_when_rec': st.mean(cards) if cards else 0,
        'full3_all': m['full3'] / (m['cells'] * SIMS) if m['cells'] else 0,
        'full3_rec': m['full3'] / draws if draws else 0,
        'disc_rate_all': m['disc'] / (m['cells'] * SIMS) if m['cells'] else 0,
        'distinct': len(expo),
        'hhi': sum((v / tot) ** 2 for v in expo.values()) if tot else 0,
        'top1': max(expo.values()) / tot if tot else 0,
        'top10': sum(v for _, v in expo.most_common(10)) / tot if tot else 0,
        'gain_med': st.median(alt_gain) if alt_gain else None, 'gain_p25': q(alt_gain, .25), 'gain_p75': q(alt_gain, .75),
        'gain_5to9': sum(1 for g in alt_gain if 5 <= g < 10) / len(alt_gain) if alt_gain else 0,
        'dist_med': st.median(alt_dist) if alt_dist else None, 'dist_p90': q(alt_dist, .9),
        'expo': expo, 'alt_gain': alt_gain,
    }


results = {}
for slug in SLUGS:
    I = load(slug)
    results[slug] = {'label': I.get('label', slug)}
    for g in GAINS:
        results[slug][g] = summarize(*run(I, g))

# ── 합계(지역을 합쳐 다시 센다 — 비율의 평균이 아니다) ─────────────────────
def total(g):
    t = Counter()
    expo = Counter()
    alt_gain, cards_sum = [], 0
    for slug in SLUGS:
        r = results[slug][g]
        t['cells'] += r['cells']; t['recommended'] += r['recommended']
        t['cards'] += r['cards_per_request'] * r['cells'] * SIMS
        t['full3'] += r['full3_all'] * r['cells'] * SIMS
        t['disc'] += r['disc_rate_all'] * r['cells'] * SIMS
        expo.update({(slug, k): v for k, v in r['expo'].items()})
        alt_gain += r['alt_gain']
    tot = sum(expo.values())
    return {
        'cells': t['cells'], 'recommended': t['recommended'],
        'rec_rate': t['recommended'] / t['cells'],
        'cards_per_request': t['cards'] / (t['cells'] * SIMS),
        'cards_when_rec': t['cards'] / (t['recommended'] * SIMS),
        'full3_all': t['full3'] / (t['cells'] * SIMS),
        'full3_rec': t['full3'] / (t['recommended'] * SIMS),
        'disc_rate_all': t['disc'] / (t['cells'] * SIMS),
        'distinct': len(expo), 'hhi': sum((v / tot) ** 2 for v in expo.values()),
        'top1': max(expo.values()) / tot, 'top10': sum(v for _, v in expo.most_common(10)) / tot,
        'gain_med': st.median(alt_gain), 'gain_p25': q(alt_gain, .25), 'gain_p75': q(alt_gain, .75),
        'gain_5to9': sum(1 for x in alt_gain if 5 <= x < 10) / len(alt_gain),
    }


T = {g: total(g) for g in GAINS}
a, b = T[5], T[10]
print('PLACE OFF 최소 개선폭 +5 → +10 (붐빔 요청 칸 전부 · 칸마다 40번 · 캐시 스냅샷 9/14~10/13)\n')
print(f'붐빔 요청 칸 {a["cells"]:,}개\n')
rows = [
    ('추천이 서는 요청', f'{a["rec_rate"]:.1%}', f'{b["rec_rate"]:.1%}', f'{(b["rec_rate"] - a["rec_rate"]) * 100:+.1f}%p'),
    ('  → 빈 목록(대안 0곳)', f'{1 - a["rec_rate"]:.1%}', f'{1 - b["rec_rate"]:.1%}', f'{((1 - b["rec_rate"]) - (1 - a["rec_rate"])) * 100:+.1f}%p'),
    ('요청당 카드 수(빈 목록 포함)', f'{a["cards_per_request"]:.2f}장', f'{b["cards_per_request"]:.2f}장', f'{b["cards_per_request"] - a["cards_per_request"]:+.2f}'),
    ('추천이 설 때 카드 수', f'{a["cards_when_rec"]:.2f}장', f'{b["cards_when_rec"]:.2f}장', f'{b["cards_when_rec"] - a["cards_when_rec"]:+.2f}'),
    ('3장 충족 — 전체 요청 기준', f'{a["full3_all"]:.1%}', f'{b["full3_all"]:.1%}', f'{(b["full3_all"] - a["full3_all"]) * 100:+.1f}%p'),
    ('3장 충족 — 추천이 설 때', f'{a["full3_rec"]:.1%}', f'{b["full3_rec"]:.1%}', f'{(b["full3_rec"] - a["full3_rec"]) * 100:+.1f}%p'),
    ('발견 카드 노출(전체 요청 기준)', f'{a["disc_rate_all"]:.1%}', f'{b["disc_rate_all"]:.1%}', f'{(b["disc_rate_all"] - a["disc_rate_all"]) * 100:+.1f}%p'),
    ('추천되는 서로 다른 장소', f'{a["distinct"]:,}곳', f'{b["distinct"]:,}곳', f'{b["distinct"] - a["distinct"]:+,}'),
    ('쏠림 HHI', f'{a["hhi"]:.4f}', f'{b["hhi"]:.4f}', f'{b["hhi"] - a["hhi"]:+.4f}'),
    ('1위 장소 비중', f'{a["top1"]:.2%}', f'{b["top1"]:.2%}', f'{(b["top1"] - a["top1"]) * 100:+.2f}%p'),
    ('상위 10곳 비중', f'{a["top10"]:.1%}', f'{b["top10"]:.1%}', f'{(b["top10"] - a["top10"]) * 100:+.1f}%p'),
    ('보여진 대안의 개선폭 p25·중앙·p75', f'{a["gain_p25"]}·{a["gain_med"]}·{a["gain_p75"]}', f'{b["gain_p25"]}·{b["gain_med"]}·{b["gain_p75"]}', ''),
    ('보여진 대안 중 개선폭 5~9', f'{a["gain_5to9"]:.1%}', f'{b["gain_5to9"]:.1%}', ''),
]
print(f'{"":34s} {"+5 (지금)":>12s} {"+10":>12s} {"변화":>10s}')
for label, x, y, z in rows:
    print(f'{label:34s} {x:>12s} {y:>12s} {z:>10s}')

print('\n지역별 — 추천이 서는 요청 · 3장 충족(전체 요청 기준) · 서로 다른 장소')
print(f'{"지역":10s} {"요청":>6s}   {"추천 +5":>8s} {"+10":>7s}   {"3장 +5":>8s} {"+10":>7s}   {"장소 +5":>7s} {"+10":>5s}')
for slug in SLUGS:
    r5, r10 = results[slug][5], results[slug][10]
    print(f'{slug:10s} {r5["cells"]:6,}   {r5["rec_rate"]:8.1%} {r10["rec_rate"]:7.1%}   {r5["full3_all"]:8.1%} {r10["full3_all"]:7.1%}   {r5["distinct"]:7,} {r10["distinct"]:5,}')


# ─────────────────────────────────────────────────────────────────────────
# 보강 — 원래 자리가 "보통"(35 ≤ 한적도 < 65)인 요청
#
# 캐시의 cells는 붐빔 자리뿐이다. 그런데 진단 화면은 보통 자리에서도 대안을 열 수 있고(한적 ≥65만 ALREADY_QUIET),
# 보통 자리는 개선폭이 작아 +10이 더 크게 걸릴 수 있다.
#
# 후보는 b2와 같은 규칙으로 다시 만든다: 카탈로그의 다른 장소 중 분류 호환 · 15km · 그날 예측 있음 · 개선폭 ≥ G · B2.
# 지역 후보가 연관 후보를 포함하는 전체 집합이라(연관은 중복을 피하려고 지역에서 빠질 뿐이다) 합집합은 정확하다.
# ⚠️ 연관 정보가 캐시에 없어 "출처마다 1자리 보장"은 흉내 내지 못한다 — 한 통에서 뽑는다.
#    추천이 서는지 · 카드 수 · 개선폭 분포는 출처 구분과 무관해 정확하고, 장소 다양성만 근사다.
#    붐빔 자리를 같은 방식으로 다시 재서 위 정확한 값과 맞대 근사의 크기를 함께 보인다.
# ─────────────────────────────────────────────────────────────────────────
def union_cells(I, lo, hi):
    cat, quiet, linked = I['catalog'], I['quiet'], I['linked']
    ids = list(cat)
    reach = {}
    for o in linked:
        oc = cat[o]
        reach[o] = [(c, b2.km(oc['xy'], cat[c]['xy'])) for c in ids if c != o and b2.compatible(oc, cat[c])]
        reach[o] = [(c, d) for c, d in reach[o] if d <= b2.MAX_KM]
    dates = sorted({d for v in quiet.values() for d in v})
    out = []
    for d in dates:
        for o in linked:
            oq = quiet[o].get(d)
            if oq is None or not (lo <= oq < hi):
                continue
            cands = [(b2.rec(quiet[c][d], dd), c, quiet[c][d], dd) for c, dd in reach[o] if c in quiet and d in quiet[c]]
            out.append((o, d, oq, cands))
    return out


def run_union(I, cells, gain):
    random.seed(SEED)
    rng = random.Random(DISC_SEED)
    grades, status = I['grades'], I['status']
    m = Counter(); expo = Counter(); alt_gain = []; cards = []
    for o, d, oq, cands in cells:
        m['cells'] += 1
        pool = [x for x in cands if x[2] - oq >= gain and not (grades.get(o, 0) == 1 and grades.get(x[1], 0) == 3)]
        if not pool:
            continue
        m['recommended'] += 1
        disc_all = [(c, dd) for c, dd in I['disc_reach'].get(o, []) if status.get(c) != 'linked']
        for _ in range(SIMS):
            drawn, rest = [], list(pool)
            while len(drawn) < LIMIT and rest:
                p = pick(rest); drawn.append(p); rest.remove(p)
            ids12 = {x[1] for x in drawn[:2]}
            dpool = [x for x in disc_all if x[0] not in ids12]
            if dpool:
                c, _ = choose(dpool, rng); shown = drawn[:2]; expo[c] += 1; n = len(shown) + 1; m['disc'] += 1
            else:
                shown = drawn; n = len(shown)
            for x in shown:
                expo[x[1]] += 1; alt_gain.append(x[2] - oq)
            cards.append(n); m['full3'] += n >= 3
    tot = sum(expo.values())
    return dict(cells=m['cells'], recommended=m['recommended'], full3=m['full3'], disc=m['disc'], cards=sum(cards),
                expo=expo, alt_gain=alt_gain, tot=tot)


def fold(parts):
    t = Counter(); expo = Counter(); gains = []
    for slug, r in parts:
        for k in ('cells', 'recommended', 'full3', 'disc', 'cards'):
            t[k] += r[k]
        expo.update({(slug, k): v for k, v in r['expo'].items()})
        gains += r['alt_gain']
    tot = sum(expo.values())
    return dict(cells=t['cells'], rec=t['recommended'] / t['cells'], empty=1 - t['recommended'] / t['cells'],
                full3_all=t['full3'] / (t['cells'] * SIMS), full3_rec=t['full3'] / (t['recommended'] * SIMS) if t['recommended'] else 0,
                cards=t['cards'] / (t['cells'] * SIMS), disc=t['disc'] / (t['cells'] * SIMS),
                distinct=len(expo), hhi=sum((v / tot) ** 2 for v in expo.values()) if tot else 0,
                g=(q(gains, .25), st.median(gains) if gains else None, q(gains, .75)),
                g59=sum(1 for x in gains if 5 <= x < 10) / len(gains) if gains else 0)


U = {('crowded', g): [] for g in GAINS}
U.update({('moderate', g): [] for g in GAINS})
for slug in SLUGS:
    I = load(slug)
    crowded = union_cells(I, 0, 35)
    moderate = union_cells(I, 35, 65)
    for g in GAINS:
        U[('crowded', g)].append((slug, run_union(I, crowded, g)))
        U[('moderate', g)].append((slug, run_union(I, moderate, g)))

print('\n\n보강 — 원래 자리가 보통(35~64)인 요청까지 (한 통에서 뽑는 근사 · 붐빔으로 근사 크기를 함께 본다)\n')
print(f'{"":30s} {"붐빔 +5":>10s} {"붐빔 +10":>10s}   {"보통 +5":>10s} {"보통 +10":>10s}')
F = {k: fold(v) for k, v in U.items()}
c5, c10, m5, m10 = F[('crowded', 5)], F[('crowded', 10)], F[('moderate', 5)], F[('moderate', 10)]
line = lambda label, f: print(f'{label:30s} {f(c5):>10s} {f(c10):>10s}   {f(m5):>10s} {f(m10):>10s}')
print(f'{"요청 칸":30s} {c5["cells"]:>10,} {c10["cells"]:>10,}   {m5["cells"]:>10,} {m10["cells"]:>10,}')
line('추천이 서는 요청', lambda f: f'{f["rec"]:.1%}')
line('빈 목록(대안 0곳)', lambda f: f'{f["empty"]:.1%}')
line('요청당 카드 수(빈 목록 포함)', lambda f: f'{f["cards"]:.2f}장')
line('3장 충족 — 전체 요청', lambda f: f'{f["full3_all"]:.1%}')
line('3장 충족 — 추천이 설 때', lambda f: f'{f["full3_rec"]:.1%}')
line('발견 카드 노출', lambda f: f'{f["disc"]:.1%}')
line('서로 다른 장소(근사)', lambda f: f'{f["distinct"]:,}곳')
line('쏠림 HHI(근사)', lambda f: f'{f["hhi"]:.4f}')
line('대안 개선폭 p25·중앙·p75', lambda f: f'{f["g"][0]}·{f["g"][1]}·{f["g"][2]}')
line('보여진 대안 중 개선폭 5~9', lambda f: f'{f["g59"]:.1%}')


# ─────────────────────────────────────────────────────────────────────────
# 곡선 — +5 · +10 · +15 · +20에서 잃는 것 (2026-09-17 추가)
#
# 이 곡선은 "얻는 것"을 말하지 않는다. 5점 더 한적한 곳으로 바꾸면 실제로 덜 붐비는지는 잴 자료가 없다.
# 보여 주는 것은 문턱마다 비는 목록·줄어드는 카드·걷히는 카드의 몫이다 — 손실이 어디서 가팔라지는지.
# 붐빔 자리는 서비스 그대로(정확), 보통 자리는 한 통에서 뽑는 근사다(위 보강과 같다).
# ─────────────────────────────────────────────────────────────────────────
CURVE = (5, 10, 15, 20)
print('\n\n곡선 — 문턱마다 잃는 것 (얻는 것은 재지 못한다)\n')
exact = {}
for g in CURVE:
    exact[g] = total(g) if g in GAINS else None
if any(v is None for v in exact.values()):
    for slug in SLUGS:
        I = load(slug)
        for g in CURVE:
            if g not in results[slug]:
                results[slug][g] = summarize(*run(I, g))
    exact = {g: total(g) for g in CURVE}

approx = {}
for slug in SLUGS:
    I = load(slug)
    moderate = union_cells(I, 35, 65)
    for g in CURVE:
        approx.setdefault(g, []).append((slug, run_union(I, moderate, g)))
approx = {g: fold(v) for g, v in approx.items()}

print('붐빔 자리 (9,349칸 · 서비스 그대로)')
print(f'  {"문턱":>4s} {"빈 목록":>8s} {"카드/요청":>9s} {"3장(추천 설 때)":>14s} {"발견 노출":>9s} {"서로 다른 장소":>13s} {"HHI":>7s}')
for g in CURVE:
    e = exact[g]
    print(f'  {"+" + str(g):>4s} {1 - e["rec_rate"]:8.1%} {e["cards_per_request"]:8.2f}장 {e["full3_rec"]:14.1%} {e["disc_rate_all"]:9.1%} {e["distinct"]:12,}곳 {e["hhi"]:7.4f}')

print('\n보통 자리 (10,530칸 · 근사)')
print(f'  {"문턱":>4s} {"빈 목록":>8s} {"카드/요청":>9s} {"3장(추천 설 때)":>14s} {"발견 노출":>9s} {"서로 다른 장소":>13s} {"HHI":>7s}')
for g in CURVE:
    a_ = approx[g]
    print(f'  {"+" + str(g):>4s} {a_["empty"]:8.1%} {a_["cards"]:8.2f}장 {a_["full3_rec"]:14.1%} {a_["disc"]:9.1%} {a_["distinct"]:12,}곳 {a_["hhi"]:7.4f}')

# +5에서 보여지던 카드 중, 각 문턱이 걷어내는 몫 — 개선폭 구간별
print('\n+5에서 보여지던 대안 카드의 개선폭 구간 (문턱을 올리면 그 아래 구간이 걷힌다)')
for label, gains in (('붐빔', [x for s in SLUGS for x in results[s][5]['alt_gain']]),
                     ('보통', [x for _, r in [(s, None) for s in SLUGS] for x in []])):
    pass
crowded_gains = [x for s in SLUGS for x in results[s][5]['alt_gain']]
moderate_gains = []
for slug in SLUGS:
    I = load(slug)
    moderate_gains += run_union(I, union_cells(I, 35, 65), 5)['alt_gain']
for label, gs in (('붐빔', crowded_gains), ('보통', moderate_gains)):
    n = len(gs)
    bands = [(5, 10), (10, 15), (15, 20)]
    print(f'  {label}: ' + ' · '.join(f'{lo}~{hi - 1}점 {sum(1 for x in gs if lo <= x < hi) / n:.1%}' for lo, hi in bands)
          + f' · 20점↑ {sum(1 for x in gs if x >= 20) / n:.1%}')
