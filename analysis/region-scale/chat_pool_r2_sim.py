# -*- coding: utf-8 -*-
"""
챗봇 지역 고르기 — 통을 "붐비지 않음 상위 절반"에서 "최소 자격선 통과 전체"로 넓히면(R2) 무엇이 바뀌나 (2026-09-16).

분석가 요청. ① 자격선은 A안(붐비지 않는 관측 비율 ≥ 50 = 기존 CALM_MAJORITY) ② 부족하면 BASE 방식으로 채우는 폴백,
그 발생률과 50 미만 카드 비율을 따로 잰다 ③ MIN_POOL 4→6 안도 비교군.

  BASE   관심사 gate → 붐비지 않음 비율 상위 절반(최소 {MIN_POOL}) → 체급 상위 3곳 제외(남는 곳 3 미만이면 2→1) → 균등 2장
  POOL6  BASE에서 최소 통만 4 → 6 (상수 하나)
  R2-A50 관심사 gate → 붐비지 않음 비율 ≥ 50 전체 → (부족하면 상위순으로 4까지 채움) → 같은 체급 제외 → 균등 2장
  R2-A40 / R2-A60  자격선 민감도. <b>고르기 위한 후보가 아니라 50이 어디쯤인지 보려는 참고값</b>이다.

⚠️ 사전 기준(실행 전에 적는다. 결과를 보고 고치지 않는다) — 넷을 동시에 만족해야 적용 후보다.
  C1 관심사 적합성: 뽑힌 카드가 전부 관심사 gate 통과 지역. 카드의 관심사 몫 평균이 BASE 대비 10% 이상 떨어지지 않는다
  C2 붐빔 방지  : 카드 붐빔 과반 비율(뽑힌 카드의 calm < 50)이 BASE 대비 +2%p 이내. 카드 최저 calm이 BASE 최저보다 낮아지지 않는다
  C3 노출 분산  : HHI가 BASE보다 낮고, 한 지역 최대 노출률 ≤ 25%
  C4 반복 완화  : 조합 굳음(뽑을 곳이 둘뿐) 0% 유지, 고유 조합 수 증가

입력: place-scale 스냅샷(2026-09-14) 집중률·카탈로그 · visitors_20250816_20260815.csv  — <b>공사 호출 없음</b>
출력: runs/chat-pool-<실행시각>/
"""
import io, os, csv, json, math, random, datetime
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
OUT = os.path.join(HERE, 'runs', 'chat-pool-' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)

def half_up(x): return int(math.floor(x + 0.5))

# ── 체급 ────────────────────────────────────────────────────────────────
vis = defaultdict(list)
for r in csv.DictReader(io.open(os.path.join(HERE, 'visitors_20250816_20260815.csv'), encoding='utf-8-sig')):
    vis[r['region']].append(float(r['nonlocal_plus_foreign']))
scale = {s: st.mean(vis[s]) for s in SLUGS}
BY_SCALE = sorted(SLUGS, key=lambda s: -scale[s])
def largest(n): return set(BY_SCALE[:n])

# ── 스냅샷 ──────────────────────────────────────────────────────────────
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
    """관심사 gate — 현재 구현 그대로. 모든 안이 공유한다."""
    rankable = [s for s in SLUGS if cs[s] is not None]
    if INTERESTS[interest] is None or not rankable: return rankable
    vals = sorted(shares[s][interest] for s in rankable); m = len(vals) // 2
    cut = vals[m] if len(vals) % 2 else (vals[m - 1] + vals[m]) / 2
    return [s for s in rankable if shares[s][interest] >= cut] or rankable

def pool_of(variant, cs, cands):
    """통과 그 통이 어떻게 만들어졌는지. (pool, 폴백 여부)"""
    ranked = sorted(cands, key=lambda s: -cs[s])
    if variant == 'BASE':
        return ranked[:min(max((len(ranked) + 1) // 2, MIN_POOL), len(ranked))], False
    if variant == 'POOL6':
        return ranked[:min(max((len(ranked) + 1) // 2, 6), len(ranked))], False
    cut = {'R2-A50': 50, 'R2-A40': 40, 'R2-A60': 60}[variant]
    passed = [s for s in ranked if cs[s] >= cut]
    if len(passed) >= MIN_POOL:
        return passed, False
    # 폴백 — 자격선을 못 채우면 BASE 방식(붐비지 않음 상위순)으로 최소 통까지 채운다
    fill = [s for s in ranked if s not in passed][:MIN_POOL - len(passed)]
    return passed + fill, True

def choices(pool):
    """체급 제외 — 현재 구현 그대로(3 → 2 → 1, 그래도 모자라면 통 전체)."""
    for n in range(LARGE, 0, -1):
        kept = [s for s in pool if s not in largest(n)]
        if len(kept) >= MIN_CHOICES:
            return kept, n
    return list(pool), 0

windows = [('7d', dates[i:i + 7]) for i in range(0, len(dates) - 6)]
windows += [('weekend', [d, (datetime.date.fromisoformat(d) + datetime.timedelta(days=1)).isoformat()])
            for d in dates if datetime.date.fromisoformat(d).weekday() == 5]
windows += [('30d', dates)]

VARIANTS = ('BASE', 'POOL6', 'R2-A40', 'R2-A50', 'R2-A60')
res = {v: {'n': 0, 'cards': Counter(), 'calm': [], 'ishare': [], 'below': 0, 'fixed': 0, 'fallback': 0,
           'pool_sizes': [], 'choice_sizes': [], 'combos': defaultdict(set), 'off_gate': 0, 'min_calm': 100,
           'by_window': defaultdict(lambda: Counter()), 'by_interest': defaultdict(lambda: {'cards': Counter(), 'pool': []})}
       for v in VARIANTS}

rng = random.Random(SEED)
for kind, w in windows:
    cs = {s: calm_share(s, w) for s in SLUGS}
    for interest in INTERESTS:
        cands = gate(cs, interest)
        if not cands: continue
        allowed = set(cands)
        for v in VARIANTS:
            R = res[v]
            pool, fell = pool_of(v, cs, cands)
            pref, _ = choices(pool)
            R['pool_sizes'].append(len(pool)); R['choice_sizes'].append(len(pref))
            R['by_interest'][interest]['pool'].append(len(pref))
            for i in range(DRAWS):
                if len(pref) >= CARD_COUNT:
                    cards = rng.sample(pref, CARD_COUNT)
                else:
                    rest = [s for s in pool if s not in pref]
                    cards = pref + rng.sample(rest, min(CARD_COUNT - len(pref), len(rest)))
                R['n'] += 1; R['fallback'] += fell; R['fixed'] += len(pref) <= CARD_COUNT
                R['combos'][(kind, interest)].add(tuple(sorted(cards)))
                K = R['by_window'][kind]; K['n'] += 1; K['fixed'] += len(pref) <= CARD_COUNT; K['fallback'] += fell
                for c in cards:
                    R['cards'][c] += 1; R['by_interest'][interest]['cards'][c] += 1
                    R['calm'].append(cs[c]); R['ishare'].append(shares[c][interest])
                    R['below'] += cs[c] < CALM_MAJORITY; R['off_gate'] += c not in allowed
                    R['min_calm'] = min(R['min_calm'], cs[c])

def hhi(counter):
    total = sum(counter.values())
    return round(sum((c / total) ** 2 for c in counter.values()), 4)

print(f'창 {len(windows)}개 × 관심사 {len(INTERESTS)} × {DRAWS}회 · seed {SEED}\n')
rows = []
for v in VARIANTS:
    R = res[v]; total = sum(R['cards'].values())
    top = max(R['cards'], key=R['cards'].get)
    combos = sum(len(x) for x in R['combos'].values())
    row = {'variant': v, 'unique_regions': len(R['cards']), 'max_region': LABEL[top],
           'max_region_pct': round(100 * R['cards'][top] / total, 1), 'hhi': hhi(R['cards']),
           'big3_pct': round(100 * sum(R['cards'][s] for s in largest(LARGE)) / total, 1),
           'card_calm_mean': round(st.mean(R['calm']), 1), 'card_calm_min': R['min_calm'],
           'below_majority_pct': round(100 * R['below'] / total, 1),
           'interest_share_mean': round(100 * st.mean(R['ishare']), 2),
           'off_gate': R['off_gate'], 'fixed_pair_pct': round(100 * R['fixed'] / R['n'], 1),
           'fallback_pct': round(100 * R['fallback'] / R['n'], 1),
           'pool_mean': round(st.mean(R['pool_sizes']), 2), 'choices_mean': round(st.mean(R['choice_sizes']), 2),
           'unique_combos': combos,
           'region_pct': {LABEL[s]: round(100 * R['cards'][s] / total, 1) for s in BY_SCALE},
           'by_window': {k: {'fixed_pair_pct': round(100 * K['fixed'] / K['n'], 1),
                             'fallback_pct': round(100 * K['fallback'] / K['n'], 1)} for k, K in R['by_window'].items()}}
    rows.append(row)
    print(f"{v:7s} 고유 {row['unique_regions']}곳 · 최대 {row['max_region']} {row['max_region_pct']}% · HHI {row['hhi']} · "
          f"상위3 {row['big3_pct']}% · 카드 calm 평균 {row['card_calm_mean']}(최저 {row['card_calm_min']}) · "
          f"50미만 카드 {row['below_majority_pct']}% · 관심사 몫 {row['interest_share_mean']}% · "
          f"통 {row['pool_mean']}→{row['choices_mean']} · 굳음 {row['fixed_pair_pct']}% · 폴백 {row['fallback_pct']}% · 조합 {row['unique_combos']}")
    print('        지역별 ' + ' · '.join(f'{k} {p}' for k, p in row['region_pct'].items()))
    print(f"        창별 {row['by_window']}")

# ── WATER 깊이 보기 ─────────────────────────────────────────────────────
print('\n== WATER(바다·물가) 따로 ==')
water_rows = []
for v in VARIANTS:
    B = res[v]['by_interest']['WATER']; total = sum(B['cards'].values())
    dist = {LABEL[s]: round(100 * B['cards'][s] / total, 1) for s in BY_SCALE if B['cards'][s]}
    water_rows.append({'variant': v, 'regions': len(B['cards']), 'pool_mean': round(st.mean(B['pool']), 2), 'dist': dist})
    print(f"{v:7s} 고유 {len(B['cards'])}곳 · 뽑을 곳 평균 {round(st.mean(B['pool']), 2)} · " + ' · '.join(f'{k} {p}' for k, p in dist.items()))

# 창별 WATER 통 구성 (7일 창 몇 개만 보인다)
print('\n-- WATER · 7일 창 표본 5개의 통 구성 --')
shown = 0
for kind, w in windows:
    if kind != '7d' or shown >= 5: continue
    shown += 1
    cs = {s: calm_share(s, w) for s in SLUGS}
    cands = gate(cs, 'WATER')
    line = f'{w[0]}~{w[-1]} gate {len(cands)}곳: ' + ' '.join(f'{LABEL[s]}{cs[s]}' for s in sorted(cands, key=lambda s: -cs[s]))
    for v in ('BASE', 'R2-A50'):
        pool, fell = pool_of(v, cs, cands); pref, n = choices(pool)
        line += f"\n         {v:7s} 통 {[LABEL[s] for s in pool]} → 뽑을 곳 {[LABEL[s] for s in pref]}" + (' (폴백)' if fell else '')
    print(line)

json.dump({'rows': rows, 'water': water_rows, 'windows': len(windows), 'draws_per_case': DRAWS, 'seed': SEED,
           'criteria': 'C1 관심사 적합성 · C2 붐빔 방지(+2%p 이내, 최저 calm 유지) · C3 HHI 감소 & 최대 노출 ≤25% · C4 굳음 0% & 조합 증가'},
          io.open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
with io.open(os.path.join(OUT, 'variants.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    wr = csv.writer(f)
    keys = ['variant', 'unique_regions', 'max_region', 'max_region_pct', 'hhi', 'big3_pct', 'card_calm_mean',
            'card_calm_min', 'below_majority_pct', 'interest_share_mean', 'fixed_pair_pct', 'fallback_pct',
            'pool_mean', 'choices_mean', 'unique_combos']
    wr.writerow(keys)
    for r in rows: wr.writerow([r[k] for k in keys])
print(f'\n결과 -> {OUT}')

# ── 진단: 지역이 어디서 빠지나 (적용 후보가 아니라 원인 찾기) ──────────────
print('\n== 깔때기 — 10곳이 어디서 줄어드나 (창×관심사 평균) ==')
print('| 안 | gate 통과 | 통(자격선/상위절반) | 체급 제외 뒤 = 뽑을 곳 | 체급이 뺀 수 |')
print('|---|--:|--:|--:|--:|')
funnel = defaultdict(lambda: {'gate': [], 'pool': [], 'pref': []})
per_interest = defaultdict(lambda: defaultdict(lambda: {'gate': [], 'pref': []}))
for kind, w in windows:
    cs = {s: calm_share(s, w) for s in SLUGS}
    for interest in INTERESTS:
        cands = gate(cs, interest)
        if not cands: continue
        for v in VARIANTS:
            pool, _ = pool_of(v, cs, cands); pref, _ = choices(pool)
            F = funnel[v]; F['gate'].append(len(cands)); F['pool'].append(len(pool)); F['pref'].append(len(pref))
            per_interest[interest][v]['gate'].append(len(cands)); per_interest[interest][v]['pref'].append(len(pref))
for v in VARIANTS:
    F = funnel[v]
    print(f"| {v} | {st.mean(F['gate']):.2f} | {st.mean(F['pool']):.2f} | {st.mean(F['pref']):.2f} | {st.mean(F['pool']) - st.mean(F['pref']):.2f} |")

print('\n== 관심사별 — gate 통과 / 실제 뽑을 곳 (BASE → R2-A50) ==')
print('| 관심사 | gate 통과 | BASE 뽑을 곳 | R2-A50 뽑을 곳 | 조합 수(BASE→R2) |')
print('|---|--:|--:|--:|--:|')
for interest in INTERESTS:
    g = per_interest[interest]['BASE']['gate']
    if not g: continue
    cb = sum(len(x) for k, x in res['BASE']['combos'].items() if k[1] == interest)
    cr = sum(len(x) for k, x in res['R2-A50']['combos'].items() if k[1] == interest)
    print(f"| {interest} | {st.mean(g):.1f} | {st.mean(per_interest[interest]['BASE']['pref']):.2f} | "
          f"{st.mean(per_interest[interest]['R2-A50']['pref']):.2f} | {cb} → {cr} |")

print('\n== 진단용(적용 후보 아님) — 체급 제외를 아예 끄면 천장이 어디인가 ==')
diag = {'n': 0, 'cards': Counter(), 'calm': [], 'below': 0, 'pref': []}
rng2 = random.Random(SEED)
for kind, w in windows:
    cs = {s: calm_share(s, w) for s in SLUGS}
    for interest in INTERESTS:
        cands = gate(cs, interest)
        if not cands: continue
        pool, _ = pool_of('R2-A50', cs, cands)
        diag['pref'].append(len(pool))
        for _ in range(DRAWS):
            cards = rng2.sample(pool, min(CARD_COUNT, len(pool)))
            diag['n'] += 1
            for c in cards:
                diag['cards'][c] += 1; diag['calm'].append(cs[c]); diag['below'] += cs[c] < CALM_MAJORITY
total = sum(diag['cards'].values()); top = max(diag['cards'], key=diag['cards'].get)
print(f"R2-A50 · 체급 제외 없음: 고유 {len(diag['cards'])}곳 · 최대 {LABEL[top]} {100 * diag['cards'][top] / total:.1f}% · "
      f"HHI {hhi(diag['cards'])} · 상위3 {100 * sum(diag['cards'][s] for s in largest(LARGE)) / total:.1f}% · "
      f"카드 calm 평균 {st.mean(diag['calm']):.1f} · 50미만 {100 * diag['below'] / total:.1f}% · 뽑을 곳 평균 {st.mean(diag['pref']):.2f}")
print('        지역별 ' + ' · '.join(f'{LABEL[s]} {100 * diag["cards"][s] / total:.1f}' for s in BY_SCALE))
