# -*- coding: utf-8 -*-
"""챗봇 지역 카드에 지역 체급(방문자 수)을 반영하면 — 오프라인 측정 (2026-09-15)

체급: 공사 OpenAPI DataLabService/locgoRegnVisitrDDList, 2025-08-16 ~ 2026-08-15 일평균 외지인+외국인(이동통신 기반 추정)
      → visitors_20250816_20260815.csv (fetch 기록 visitors_meta.json)
지역 프로필: 스냅샷 analysis/place-scale/b2-runs/20260914_225219 의 공사 응답 그대로
  quietShare = 창 안 (예측 이름 × 날짜) 관측 중 한적도 ≥ 65 비율 (KtoRegionProfileProvider.windowOf)
  shares     = 카탈로그에서 관심사 분류가 차지하는 몫 (Interest.matches · sharesOf)
뽑기: RegionChatPicker 그대로 — 관심사 중앙값 이상 → 한적 비율 내림차순(동률은 SupportedRegion 순) 상위 절반(최소 4) → 균등 2장

안
  BASE  지금
  S1    1+1 — 카드 1은 통에서 균등, 카드 2는 통 안의 "체급 하위 절반"(10개 지역 방문자 중앙값 미만)에서 균등. 없으면 통에서 균등
  S2    1+1 확장 — 카드 2를 통 밖까지(관심사 필터를 통과한 전체) 체급 하위 절반에서 균등. 없으면 통에서 균등
  S3    카드 2에서 체급 상위 3곳(제주시·서귀포·경주)만 제외

사전 기준 (실행 전에 정함)
  ① 체급 상위 3곳의 카드 비중이 줄어야 한다
  ② 보여준 카드의 한적 비율 평균 하락 ≤ 2.0%p
  ③ 한 지역의 카드 비중 ≤ 25% (10곳 균등이면 20%)

⚠️ 방문자 수는 과거 실적이다(최신 8월 중순). 체급(1년 평균)으로만 쓰고 이번 주 판단에는 쓰지 않는다.
실행: python analysis/region-scale/chat_scale_sim.py
"""
import csv, datetime, io, json, math, os, random, statistics as st, sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SNAP = os.path.join(ROOT, 'analysis', 'place-scale', 'b2-runs', '20260914_225219', 'snapshots')
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']   # SupportedRegion 순서(여수 제외)
LABEL = {'gyeongju': '경주', 'jeju': '제주시', 'seogwipo': '서귀포', 'sokcho': '속초', 'taean': '태안', 'chuncheon': '춘천', 'gapyeong': '가평', 'chungju': '충주', 'tongyeong': '통영', 'namwon': '남원'}
INTERESTS = {'NONE': None, 'FOOD': ('FD', None), 'WATER': ('NA', 'NA02'), 'NATURE': ('NA', None), 'HISTORY': ('HS', None),
             'CULTURE': ('VE', None), 'LEISURE': ('LS', None), 'EXPERIENCE': ('EX', None), 'SHOPPING': ('SH', None)}
CARD_COUNT, MIN_POOL, SIMS, SEED = 2, 4, 4000, 20260915
OUT = os.path.join(HERE, 'runs', 'chat-scale-' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)


def half_up(x): return int(math.floor(x + 0.5))


# ── 체급 ────────────────────────────────────────────────────────────────
vis = defaultdict(list)
for r in csv.DictReader(io.open(os.path.join(HERE, 'visitors_20250816_20260815.csv'), encoding='utf-8-sig')):
    vis[r['region']].append(float(r['nonlocal_plus_foreign']))
scale = {s: st.mean(vis[s]) for s in SLUGS}
median_scale = st.median(scale.values())
SMALL = {s for s in SLUGS if scale[s] < median_scale}
BIG3 = set(sorted(SLUGS, key=lambda s: -scale[s])[:3])

# ── 스냅샷에서 지역 프로필 재료 ───────────────────────────────────────────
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
    shares[s] = {k: (sum(1 for c1, c2 in cat if c1 == v[0] and (v[1] is None or c2 == v[1])) / len(cat) if v else 0.0) for k, v in INTERESTS.items()}
dates = sorted(dates)


def quiet_share(s, window):
    obs = quiet = 0
    for series in forecast[s].values():
        for d in window:
            if d in series:
                obs += 1; quiet += series[d] >= 65
    return half_up(100 * quiet / obs) if obs else None


def candidates(qs, interest):
    rankable = [s for s in SLUGS if qs[s] is not None]
    if INTERESTS[interest] is None or not rankable: return rankable
    vals = sorted(shares[s][interest] for s in rankable); m = len(vals) // 2
    cut = vals[m] if len(vals) % 2 else (vals[m - 1] + vals[m]) / 2
    kept = [s for s in rankable if shares[s][interest] >= cut]
    return kept or rankable


def pool_of(qs, cands):
    ranked = sorted(cands, key=lambda s: -qs[s])        # 파이썬 sorted는 안정 정렬 — 동률은 SupportedRegion 순
    half = (len(ranked) + 1) // 2
    return ranked[:min(max(half, MIN_POOL), len(ranked))]


def draw(variant, qs, cands, rng):
    pool = pool_of(qs, cands)
    if not pool: return [], False
    first = rng.choice(pool); rest = [s for s in pool if s != first]
    if variant == 'BASE' or not rest and variant != 'S2':
        return [first] + ([rng.choice(rest)] if rest else []), False
    if variant == 'S1': second_pool = [s for s in rest if s in SMALL]
    elif variant == 'S2': second_pool = [s for s in cands if s != first and s in SMALL]
    else: second_pool = [s for s in rest if s not in BIG3]
    if second_pool: return [first, rng.choice(second_pool)], False
    return [first] + ([rng.choice(rest)] if rest else []), True


# 창: 7일 창 전부 · 주말(토·일) · 30일 전체
windows = [('7d', dates[i:i + 7]) for i in range(0, len(dates) - 6)]
windows += [('weekend', [d, (datetime.date.fromisoformat(d) + datetime.timedelta(days=1)).isoformat()]) for d in dates if datetime.date.fromisoformat(d).weekday() == 5]
windows += [('30d', dates)]
rng = random.Random(SEED)
res = {v: {'cards': Counter(), 'qs': [], 'scale': [], 'fallback': 0, 'n': 0, 'pairs': Counter()} for v in ('BASE', 'S1', 'S2', 'S3')}
for kind, w in windows:
    qs = {s: quiet_share(s, w) for s in SLUGS}
    for interest in INTERESTS:
        cands = candidates(qs, interest)
        for v in res:
            R = res[v]
            for _ in range(SIMS // len(INTERESTS)):
                cards, fb = draw(v, qs, cands, rng)
                R['n'] += 1; R['fallback'] += fb; R['pairs'][tuple(sorted(cards))] += 1
                for c in cards: R['cards'][c] += 1; R['qs'].append(qs[c]); R['scale'].append(scale[c])

print('체급(일평균 외지인+외국인):', ' · '.join(f'{LABEL[s]} {scale[s]/1e4:.1f}만' for s in sorted(SLUGS, key=lambda s: -scale[s])))
print(f'하위 절반(중앙값 {median_scale/1e4:.1f}만 미만): {", ".join(LABEL[s] for s in SLUGS if s in SMALL)} · 상위 3: {", ".join(LABEL[s] for s in BIG3)}')
print(f'창 {len(windows)}개(7일 {sum(k=="7d" for k,_ in windows)} · 주말 {sum(k=="weekend" for k,_ in windows)} · 30일 1) × 관심사 9 × {SIMS // len(INTERESTS)}회\n')
B = res['BASE']; rows = []
for v, R in res.items():
    tot = sum(R['cards'].values()); share = {s: R['cards'][s] / tot for s in SLUGS}
    big3 = sum(share[s] for s in BIG3); small = sum(share[s] for s in SMALL); mx = max(share.values())
    hhi = sum(x * x for x in share.values()); mq = st.mean(R['qs']); ms = st.mean(R['scale'])
    judge = {'①': v == 'BASE' or big3 < sum(B['cards'][s] for s in BIG3) / sum(B['cards'].values()),
             '②': mq >= st.mean(B['qs']) - 2.0, '③': mx <= 0.25}
    print(f'{v:4s} 상위3 비중 {100*big3:5.1f}% · 하위 절반 비중 {100*small:5.1f}% · 카드 한적 비율 평균 {mq:5.2f} · 카드 평균 체급 {ms/1e4:5.1f}만 · 한 지역 최대 {100*mx:4.1f}% · HHI {hhi:.4f} '
          f'· 대체(하위 후보 없음) {100*R["fallback"]/R["n"]:.1f}% · 판정 {"".join(k + ("O" if x else "X") for k, x in judge.items()) if v != "BASE" else "-"}')
    print('     지역별: ' + ' · '.join(f'{LABEL[s]} {100*share[s]:.1f}' for s in sorted(SLUGS, key=lambda s: -scale[s])))
    rows.append([v, big3, small, mq, ms, mx, hhi, R['fallback'] / R['n']] + [share[s] for s in SLUGS])
with io.open(os.path.join(OUT, 'variants.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.writer(f); w.writerow(['variant', 'big3_share', 'small_half_share', 'mean_card_quiet_share', 'mean_card_scale', 'max_region_share', 'hhi', 'fallback'] + [f'share_{s}' for s in SLUGS]); w.writerows(rows)
# 창 종류별 한적 비율 하락(주말처럼 좁은 창에서 더 떨어지는지)
print('\n창 종류별 카드 한적 비율 평균 (BASE → S1 → S2 → S3) — 다시 뽑아 잰다')
for kind in ('7d', 'weekend', '30d'):
    r2 = random.Random(SEED); out = {}
    for v in res:
        q = []
        for k, w in windows:
            if k != kind: continue
            qs = {s: quiet_share(s, w) for s in SLUGS}
            for interest in INTERESTS:
                cands = candidates(qs, interest)
                for _ in range(200):
                    cards, _ = draw(v, qs, cands, r2); q += [qs[c] for c in cards]
        out[v] = st.mean(q)
    print(f'  {kind:7s} ' + ' → '.join(f'{out[v]:.1f}' for v in res))
json.dump({'scale': scale, 'small_half': sorted(SMALL), 'big3': sorted(BIG3), 'windows': len(windows), 'sims_per_interest': SIMS // len(INTERESTS)},
          io.open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'\n결과 -> {OUT}')
