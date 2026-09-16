# -*- coding: utf-8 -*-
"""
챗봇 지역 카드 — 체급 제외를 <b>두 카드 모두</b>가 아니라 <b>한 카드만</b>에 걸면 어떻게 되나 (S1, 2026-09-16 분석가 요청).

  BASE        gate → 붐비지 않음 상위 절반(최소 4) → 체급 상위 3곳 제외(남는 곳 3 미만이면 2→1) → 그 안에서 균등 2장
  S1          같은 통. 카드 1은 BASE와 똑같이 체급 제외를 지나 균등 1장.
              카드 2는 <b>같은 통에서 체급 제외 없이</b>, 카드 1만 빼고 균등 1장. ⚠️ 큰 지역을 강제로 넣는 것이 아니다 —
              체급 때문에 빠졌던 지역에 다시 자격을 줄 뿐이고, 뽑기는 적격 후보 전체에서 균등이다.
  NOSCALE-B   같은 통에서 체급 제외를 아예 안 한다(통제군 — S1과 통이 같아 체급 변수만 갈린다)
  NOSCALE-R2  2026-09-16 앞선 실험의 그 값(R2-A50 통 + 체급 없음). 분석가가 인용한 상위3 36.1%와 이어 보려고 함께 둔다

⚠️ 사전 판정 기준 (분석가가 준 A~E 그대로. 결과를 보고 고치지 않는다)
  A 관심사 적합성 : gate 밖 지역 노출 0%
  B 혼잡 품질     : 50 미만 카드 비율 ≤ 10.0% (BASE 8.0% + 2%p)
  C 반복 완화     : WATER 최종 추천 가능 지역이 BASE 3곳보다 증가 · WATER 최대 단일 노출 BASE보다 감소 · 조합 굳음 0%
  D 전체 분산     : HHI < 0.1297 · 최대 단일 지역 노출 ≤ 19.5%
  E 체급 안전성   : 상위 3곳 노출이 체급 OFF(36.1%) 수준으로 커지면 기각. BASE 9.3%보다 늘 수는 있으나 증가폭과 얻는 분산을 함께 본다

입력: place-scale 스냅샷(2026-09-14) · visitors_20250816_20260815.csv — <b>공사 호출 없음 · 서비스 코드 변경 없음</b>
출력: runs/chat-split-<실행시각>/
"""
import io, os, csv, json, math, random, datetime, itertools
import statistics as st
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SNAP = os.path.join(ROOT, 'analysis', 'place-scale', 'b2-runs', '20260914_225219', 'snapshots')
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']
LABEL = {'gyeongju': '경주', 'jeju': '제주시', 'seogwipo': '서귀포', 'sokcho': '속초', 'taean': '태안', 'chuncheon': '춘천',
         'gapyeong': '가평', 'chungju': '충주', 'tongyeong': '통영', 'namwon': '남원'}
INTERESTS = {'NONE': None, 'FOOD': ('FD', None), 'WATER': ('NA', 'NA02'), 'NATURE': ('NA', None), 'HISTORY': ('HS', None),
             'CULTURE': ('VE', None), 'LEISURE': ('LS', None), 'EXPERIENCE': ('EX', None), 'SHOPPING': ('SH', None)}
CARD_COUNT, MIN_POOL, LARGE, MIN_CHOICES, CALM_MAJORITY = 2, 4, 3, 3, 50
DRAWS, SEED = 444, 20260916
OUT = os.path.join(HERE, 'runs', 'chat-split-' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)

def half_up(x): return int(math.floor(x + 0.5))

vis = defaultdict(list)
for r in csv.DictReader(io.open(os.path.join(HERE, 'visitors_20250816_20260815.csv'), encoding='utf-8-sig')):
    vis[r['region']].append(float(r['nonlocal_plus_foreign']))
scale = {s: st.mean(vis[s]) for s in SLUGS}
BY_SCALE = sorted(SLUGS, key=lambda s: -scale[s])
BIG3 = set(BY_SCALE[:LARGE])
def largest(n): return set(BY_SCALE[:n])

forecast, shares, dates = {}, {}, set()
for s in SLUGS:
    rates = defaultdict(dict)
    for it in json.load(io.open(os.path.join(SNAP, s, 'congestion_items.json'), encoding='utf-8')):
        d = str(it.get('baseYmd', '')).strip(); n = (it.get('tAtsNm') or '').strip()
        try: v = float(it['cnctrRate'])
        except (TypeError, ValueError, KeyError): continue
        if len(d) == 8 and n:
            day = f'{d[:4]}-{d[4:6]}-{d[6:]}'; rates[n][day] = half_up(max(0.0, min(100.0, 100 - v))); dates.add(day)
    forecast[s] = rates
    cat = []
    for it in json.load(io.open(os.path.join(SNAP, s, 'catalog_items.json'), encoding='utf-8')):
        try: x, y = float(it.get('mapx')), float(it.get('mapy'))
        except (TypeError, ValueError): continue
        c1 = (it.get('lclsSystm1') or '').strip()
        if str(it.get('contentid', '')).strip() and (it.get('title') or '').strip() and c1 and 33.0 <= y <= 38.7 and 124.5 <= x <= 132.0:
            cat.append((c1, (it.get('lclsSystm2') or '').strip()))
    shares[s] = {k: (sum(1 for c1, c2 in cat if c1 == v[0] and (v[1] is None or c2 == v[1])) / len(cat) if v else 0.0)
                 for k, v in INTERESTS.items()}
dates = sorted(dates)

def calm_share(s, window):
    obs = calm = 0
    for series in forecast[s].values():
        for d in window:
            if d in series:
                obs += 1; calm += series[d] >= 35
    return half_up(100 * calm / obs) if obs else None

def gate(cs, interest):
    rankable = [s for s in SLUGS if cs[s] is not None]
    if INTERESTS[interest] is None or not rankable: return rankable
    vals = sorted(shares[s][interest] for s in rankable); m = len(vals) // 2
    cut = vals[m] if len(vals) % 2 else (vals[m - 1] + vals[m]) / 2
    return [s for s in rankable if shares[s][interest] >= cut] or rankable

def base_pool(cs, cands):
    ranked = sorted(cands, key=lambda s: -cs[s])
    return ranked[:min(max((len(ranked) + 1) // 2, MIN_POOL), len(ranked))]

def r2_pool(cs, cands):
    ranked = sorted(cands, key=lambda s: -cs[s])
    passed = [s for s in ranked if cs[s] >= CALM_MAJORITY]
    if len(passed) >= MIN_POOL: return passed
    return passed + [s for s in ranked if s not in passed][:MIN_POOL - len(passed)]

def after_scale(pool):
    """체급 제외 — 현재 구현 그대로(3 → 2 → 1, 그래도 모자라면 통 전체)."""
    for n in range(LARGE, 0, -1):
        kept = [s for s in pool if s not in largest(n)]
        if len(kept) >= MIN_CHOICES: return kept
    return list(pool)

def possible_pairs(variant, pool, pref):
    """그 (창, 관심사)에서 나올 수 있는 <b>서로 다른 두 지역 조합</b>의 수. 굳음 판정에 쓴다."""
    if variant == 'S1':
        return {tuple(sorted((a, b))) for a in pref for b in pool if a != b}
    src = pref if variant == 'BASE' else pool
    return {tuple(sorted(c)) for c in itertools.combinations(src, 2)}

def draw(variant, pool, pref, rng):
    if variant == 'S1':
        if not pref: return rng.sample(pool, min(CARD_COUNT, len(pool)))
        first = rng.choice(pref)
        rest = [s for s in pool if s != first]          # ← 체급을 이유로 빼지 않는다
        return [first] + ([rng.choice(rest)] if rest else [])
    src = pref if variant == 'BASE' else pool
    if len(src) >= CARD_COUNT: return rng.sample(src, CARD_COUNT)
    rest = [s for s in pool if s not in src]
    return list(src) + rng.sample(rest, min(CARD_COUNT - len(src), len(rest)))

windows = [('7d', dates[i:i + 7]) for i in range(0, len(dates) - 6)]
windows += [('weekend', [d, (datetime.date.fromisoformat(d) + datetime.timedelta(days=1)).isoformat()])
            for d in dates if datetime.date.fromisoformat(d).weekday() == 5]
windows += [('30d', dates)]

VARIANTS = ('BASE', 'S1', 'NOSCALE-B', 'NOSCALE-R2')
res = {v: {'n': 0, 'cards': Counter(), 'calm': [], 'ishare': [], 'below': 0, 'off_gate': 0, 'fixed': 0,
           'min_calm': 100, 'combos': defaultdict(set), 'reach': [], 'c1': [], 'c2': [],
           'card_slot': {0: Counter(), 1: Counter()},
           'by_interest': defaultdict(lambda: {'cards': Counter(), 'c1': [], 'c2': [], 'reach': [], 'pairs': []})}
       for v in VARIANTS}

rng = random.Random(SEED)
for kind, w in windows:
    cs = {s: calm_share(s, w) for s in SLUGS}
    for interest in INTERESTS:
        cands = gate(cs, interest)
        if not cands: continue
        allowed = set(cands)
        pools = {'BASE': base_pool(cs, cands), 'S1': base_pool(cs, cands),
                 'NOSCALE-B': base_pool(cs, cands), 'NOSCALE-R2': r2_pool(cs, cands)}
        for v in VARIANTS:
            R = res[v]; pool = pools[v]; pref = after_scale(pool)
            pairs = possible_pairs(v, pool, pref)
            reach = len({s for p in pairs for s in p}) or len(pool)
            c1 = len(pref) if v in ('BASE', 'S1') else len(pool)
            c2 = len(pool) - 1 if v == 'S1' else c1
            R['reach'].append(reach); R['c1'].append(c1); R['c2'].append(c2)
            B = R['by_interest'][interest]
            B['c1'].append(c1); B['c2'].append(c2); B['reach'].append(reach); B['pairs'].append(len(pairs))
            for _ in range(DRAWS):
                cards = draw(v, pool, pref, rng)
                R['n'] += 1; R['fixed'] += len(pairs) <= 1
                R['combos'][(kind, interest)].add(tuple(sorted(cards)))
                for slot, c in enumerate(cards):
                    R['cards'][c] += 1; B['cards'][c] += 1; R['card_slot'][slot][c] += 1
                    R['calm'].append(cs[c]); R['ishare'].append(shares[c][interest])
                    R['below'] += cs[c] < CALM_MAJORITY; R['off_gate'] += c not in allowed
                    R['min_calm'] = min(R['min_calm'], cs[c])

def hhi(counter):
    total = sum(counter.values())
    return round(sum((c / total) ** 2 for c in counter.values()), 4)

print(f'창 {len(windows)}개 × 관심사 {len(INTERESTS)} × {DRAWS}회 · seed {SEED}\n')
rows = []
for v in VARIANTS:
    R = res[v]; total = sum(R['cards'].values()); top = max(R['cards'], key=R['cards'].get)
    row = {'variant': v, 'unique_regions': len(R['cards']), 'max_region': LABEL[top],
           'max_region_pct': round(100 * R['cards'][top] / total, 1), 'hhi': hhi(R['cards']),
           'big3_pct': round(100 * sum(R['cards'][s] for s in BIG3) / total, 1),
           'card_calm_mean': round(st.mean(R['calm']), 1), 'card_calm_min': R['min_calm'],
           'below_majority_pct': round(100 * R['below'] / total, 1),
           'interest_share_mean': round(100 * st.mean(R['ishare']), 2),
           'off_gate_pct': round(100 * R['off_gate'] / total, 2),
           'fixed_pair_pct': round(100 * R['fixed'] / R['n'], 1),
           'card1_pool_mean': round(st.mean(R['c1']), 2), 'card2_pool_mean': round(st.mean(R['c2']), 2),
           'reachable_mean': round(st.mean(R['reach']), 2),
           'unique_combos': sum(len(x) for x in R['combos'].values()),
           'region_pct': {LABEL[s]: round(100 * R['cards'][s] / total, 1) for s in BY_SCALE}}
    rows.append(row)
    print(f"{v:11s} 고유 {row['unique_regions']}곳 · 최대 {row['max_region']} {row['max_region_pct']}% · HHI {row['hhi']} · "
          f"상위3 {row['big3_pct']}% · calm 평균 {row['card_calm_mean']}(최저 {row['card_calm_min']}) · 50미만 {row['below_majority_pct']}% · "
          f"관심사 몫 {row['interest_share_mean']}% · gate밖 {row['off_gate_pct']}% · 카드1 {row['card1_pool_mean']} / 카드2 {row['card2_pool_mean']} · "
          f"닿는 지역 {row['reachable_mean']} · 굳음 {row['fixed_pair_pct']}% · 조합 {row['unique_combos']}")
    print('            지역별 ' + ' · '.join(f'{k} {p}' for k, p in row['region_pct'].items()))

print('\n== S1 자리별 — 카드 1(체급 적용) vs 카드 2(체급 없음) ==')
R = res['S1']
for slot in (0, 1):
    C = R['card_slot'][slot]; t = sum(C.values())
    print(f"  카드 {slot + 1}: 상위3 {100 * sum(C[s] for s in BIG3) / t:.1f}% · " +
          ' · '.join(f'{LABEL[s]} {100 * C[s] / t:.1f}' for s in BY_SCALE if C[s]))

print('\n== 관심사별 후보 수 (gate → 카드1 / 카드2 → 닿는 지역) ==')
print('| 관심사 | gate | BASE 카드1=카드2 | BASE 닿는 곳 | S1 카드1 | S1 카드2 | S1 닿는 곳 | 가능한 조합 BASE→S1 |')
print('|---|--:|--:|--:|--:|--:|--:|--:|')
for interest in INTERESTS:
    gb = res['BASE']['by_interest'][interest]; gs = res['S1']['by_interest'][interest]
    if not gb['c1']: continue
    g = st.mean([len(gate({s: calm_share(s, w) for s in SLUGS}, interest)) for _, w in windows])
    print(f"| {interest} | {g:.1f} | {st.mean(gb['c1']):.2f} | {st.mean(gb['reach']):.2f} | {st.mean(gs['c1']):.2f} | "
          f"{st.mean(gs['c2']):.2f} | {st.mean(gs['reach']):.2f} | {st.mean(gb['pairs']):.1f} → {st.mean(gs['pairs']):.1f} |")

print('\n== WATER 따로 ==')
for v in VARIANTS:
    B = res[v]['by_interest']['WATER']; t = sum(B['cards'].values())
    print(f"{v:11s} 닿는 지역 {st.mean(B['reach']):.2f}곳 · 카드1 {st.mean(B['c1']):.2f} / 카드2 {st.mean(B['c2']):.2f} · "
          f"가능 조합 {st.mean(B['pairs']):.1f} · " + ' · '.join(f'{LABEL[s]} {100 * B["cards"][s] / t:.1f}' for s in BY_SCALE if B['cards'][s]))
print('\n-- WATER · 7일 창 표본 3개 --')
shown = 0
for kind, w in windows:
    if kind != '7d' or shown >= 3: continue
    shown += 1
    cs = {s: calm_share(s, w) for s in SLUGS}
    cands = gate(cs, 'WATER'); pool = base_pool(cs, cands); pref = after_scale(pool)
    print(f"{w[0]}~{w[-1]} gate {[f'{LABEL[s]}{cs[s]}' for s in sorted(cands, key=lambda s: -cs[s])]}")
    print(f"           통 {[LABEL[s] for s in pool]}")
    print(f"           BASE 두 장 모두 {[LABEL[s] for s in pref]} → 조합 {len(possible_pairs('BASE', pool, pref))}가지")
    print(f"           S1   카드1 {[LABEL[s] for s in pref]} · 카드2 {[LABEL[s] for s in pool]}(카드1 제외) → 조합 {len(possible_pairs('S1', pool, pref))}가지")

json.dump({'rows': rows, 'windows': len(windows), 'draws_per_case': DRAWS, 'seed': SEED,
           'criteria': 'A gate밖 0% · B 50미만 ≤10.0% · C WATER 닿는 지역 >3 & WATER 최대 노출 감소 & 굳음 0% · D HHI <0.1297 & 최대 ≤19.5% · E 상위3 증가폭 평가',
           'water': {v: {'reach': round(st.mean(res[v]['by_interest']['WATER']['reach']), 2),
                         'pairs': round(st.mean(res[v]['by_interest']['WATER']['pairs']), 1),
                         'dist': {LABEL[s]: round(100 * res[v]['by_interest']['WATER']['cards'][s] /
                                                  sum(res[v]['by_interest']['WATER']['cards'].values()), 1)
                                  for s in BY_SCALE if res[v]['by_interest']['WATER']['cards'][s]}} for v in VARIANTS}},
          io.open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
with io.open(os.path.join(OUT, 'variants.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    wr = csv.writer(f)
    keys = ['variant', 'unique_regions', 'max_region', 'max_region_pct', 'hhi', 'big3_pct', 'card_calm_mean',
            'card_calm_min', 'below_majority_pct', 'interest_share_mean', 'off_gate_pct', 'fixed_pair_pct',
            'card1_pool_mean', 'card2_pool_mean', 'reachable_mean', 'unique_combos']
    wr.writerow(keys)
    for r in rows: wr.writerow([r[k] for k in keys])
print(f'\n결과 -> {OUT}')

# ── E 판정 보강: "한 장은 작은 곳"이 지켜지나 ─────────────────────────────
print('\n== 카드 쌍 구성 — 두 장 다 대형(상위3)인 경우가 있나 ==')
print('| 안 | 두 장 다 상위3 | 한 장만 상위3 | 둘 다 아님 | 제주시 포함 | 상위3 노출 |')
print('|---|--:|--:|--:|--:|--:|')
rng3 = random.Random(SEED)
pair_stats = {}
for v in VARIANTS:
    both = one = none = jeju = n = 0
    r = random.Random(SEED)
    for kind, w in windows:
        cs = {s: calm_share(s, w) for s in SLUGS}
        for interest in INTERESTS:
            cands = gate(cs, interest)
            if not cands: continue
            pool = r2_pool(cs, cands) if v == 'NOSCALE-R2' else base_pool(cs, cands)
            pref = after_scale(pool)
            for _ in range(DRAWS):
                cards = draw(v, pool, pref, r)
                k = sum(1 for c in cards if c in BIG3)
                n += 1; both += k == 2; one += k == 1; none += k == 0
                jeju += 'jeju' in cards
    big3 = next(row['big3_pct'] for row in rows if row['variant'] == v)
    pair_stats[v] = {'both': round(100 * both / n, 1), 'one': round(100 * one / n, 1),
                     'none': round(100 * none / n, 1), 'jeju': round(100 * jeju / n, 1), 'big3': big3}
    print(f"| {v} | {pair_stats[v]['both']}% | {pair_stats[v]['one']}% | {pair_stats[v]['none']}% | {pair_stats[v]['jeju']}% | {big3}% |")

print('\n== E 효율 — 상위3 노출 1%p를 내주고 HHI를 얼마나 얻나 (BASE 기준) ==')
b = next(row for row in rows if row['variant'] == 'BASE')
for row in rows:
    if row['variant'] == 'BASE': continue
    d_big3 = row['big3_pct'] - b['big3_pct']; d_hhi = b['hhi'] - row['hhi']
    print(f"  {row['variant']:11s} 상위3 +{d_big3:.1f}%p · HHI −{d_hhi:.4f} ({100 * d_hhi / b['hhi']:.1f}%) · "
          f"%p당 HHI −{d_hhi / d_big3:.5f} · 최대 노출 {b['max_region_pct']}→{row['max_region_pct']}% · 조합 {b['unique_combos']}→{row['unique_combos']}")
print(f"  참고: 10곳 균등 무작위면 상위3 노출은 30.0%다. BASE 13.3%는 그 절반 이하, NOSCALE-B 28.2%는 거의 균등.")

json.dump(pair_stats, io.open(os.path.join(OUT, 'pair_stats.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
