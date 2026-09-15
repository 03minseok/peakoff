# -*- coding: utf-8 -*-
"""
챗봇 지역 카드 — 붐비지 않음 통에서 상위 3곳을 뺐을 때 후보가 둘뿐이면 조합이 굳는다. 완화 규칙을 잰다 (2026-09-15).

  NEW   붐비지 않음(한적도 ≥ 35) 비율 순 위쪽 절반(최소 4) → 방문 규모 상위 3곳을 두 카드 모두에서 뺀다
        → 남은 곳에서 균등 2장. 둘이 안 되면 뺐던 곳으로 채운다  (커밋 d2facd7)
  RELAX 같은 통에서 상위 3곳을 빼 보고, 남은 곳이 3곳 미만이면 2곳 → 1곳 제외로 줄인다.
        1곳을 빼도 3곳 미만이면 통 전체에서 균등 2장

재는 것: 상위 3곳 카드 비중 · 한 지역 최대 비중 · 카드 붐빔 비율 · "방문 적은 편" 줄이 붙는 카드 비율
        · 뽑을 곳이 딱 둘이라 조합이 하나로 굳는 비율 · 뽑힌 둘이 모두 붐빔 과반인 비율(날짜 안내)
입력: place-scale 스냅샷(2026-09-14)의 집중률·카탈로그 · visitors_20250816_20260815.csv(gitignore, 공사 방문자 수 OpenAPI 응답 요약)
출력: runs/chat-calm-<실행시각>/  (키·요청 URL 저장 안 함)
"""
import io, os, csv, json, math, random, datetime
import statistics as st
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SNAP = os.path.join(ROOT, 'analysis', 'place-scale', 'b2-runs', '20260914_225219', 'snapshots')
SLUGS = ['gyeongju', 'jeju', 'seogwipo', 'sokcho', 'taean', 'chuncheon', 'gapyeong', 'chungju', 'tongyeong', 'namwon']   # 여수 제외
LABEL = {'gyeongju': '경주', 'jeju': '제주시', 'seogwipo': '서귀포', 'sokcho': '속초', 'taean': '태안', 'chuncheon': '춘천',
         'gapyeong': '가평', 'chungju': '충주', 'tongyeong': '통영', 'namwon': '남원'}
INTERESTS = {'NONE': None, 'FOOD': ('FD', None), 'WATER': ('NA', 'NA02'), 'NATURE': ('NA', None), 'HISTORY': ('HS', None),
             'CULTURE': ('VE', None), 'LEISURE': ('LS', None), 'EXPERIENCE': ('EX', None), 'SHOPPING': ('SH', None)}
CARD_COUNT, MIN_POOL, LARGE, MIN_CHOICES, CALM_MAJORITY = 2, 4, 3, 3, 50
DRAWS, SEED = 444, 20260915
OUT = os.path.join(HERE, 'runs', 'chat-calm-' + datetime.datetime.now().strftime('%Y%m%d_%H%M%S')); os.makedirs(OUT)


def half_up(x): return int(math.floor(x + 0.5))


# ── 체급 ────────────────────────────────────────────────────────────────
vis = defaultdict(list)
for r in csv.DictReader(io.open(os.path.join(HERE, 'visitors_20250816_20260815.csv'), encoding='utf-8-sig')):
    vis[r['region']].append(float(r['nonlocal_plus_foreign']))
scale = {s: st.mean(vis[s]) for s in SLUGS}
BY_SCALE = sorted(SLUGS, key=lambda s: -scale[s])
median_scale = st.median(scale.values())
SMALL = {s for s in SLUGS if scale[s] < median_scale}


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


def candidates(cs, interest):
    rankable = [s for s in SLUGS if cs[s] is not None]
    if INTERESTS[interest] is None or not rankable: return rankable
    vals = sorted(shares[s][interest] for s in rankable); m = len(vals) // 2
    cut = vals[m] if len(vals) % 2 else (vals[m - 1] + vals[m]) / 2
    return [s for s in rankable if shares[s][interest] >= cut] or rankable


def pool_of(cs, cands):
    ranked = sorted(cands, key=lambda s: -cs[s])
    return ranked[:min(max((len(ranked) + 1) // 2, MIN_POOL), len(ranked))]


def choices(variant, pool):
    """뽑을 곳 목록과 몇 곳을 뺐는지. NEW는 둘 미만일 때 채우기를 draw에서 한다."""
    if variant == 'NEW':
        return [s for s in pool if s not in largest(LARGE)], LARGE
    for n in range(LARGE, 0, -1):
        kept = [s for s in pool if s not in largest(n)]
        if len(kept) >= MIN_CHOICES:
            return kept, n
    return list(pool), 0


def draw(variant, pool, rng):
    pref, n = choices(variant, pool)
    if len(pref) >= CARD_COUNT:
        return rng.sample(pref, CARD_COUNT), n, len(pref)
    rest = [s for s in pool if s not in pref]
    return pref + rng.sample(rest, min(CARD_COUNT - len(pref), len(rest))), 'fill', len(pool)


windows = [('7d', dates[i:i + 7]) for i in range(0, len(dates) - 6)]
windows += [('weekend', [d, (datetime.date.fromisoformat(d) + datetime.timedelta(days=1)).isoformat()])
            for d in dates if datetime.date.fromisoformat(d).weekday() == 5]
windows += [('30d', dates)]

rng = random.Random(SEED)
VARIANTS = ('NEW', 'RELAX')
res = {v: {'n': 0, 'cards': Counter(), 'crowd': [], 'few': 0, 'fixed': 0, 'warn': 0, 'level': Counter(),
           'kind': defaultdict(lambda: Counter())} for v in VARIANTS}
fixed_cases = {v: Counter() for v in VARIANTS}
for kind, w in windows:
    cs = {s: calm_share(s, w) for s in SLUGS}
    for interest in INTERESTS:
        pool = pool_of(cs, candidates(cs, interest))
        if not pool: continue
        for v in VARIANTS:
            R = res[v]
            for _ in range(DRAWS):
                cards, level, options = draw(v, pool, rng)
                R['n'] += 1; R['level'][level] += 1
                fixed = options <= CARD_COUNT
                R['fixed'] += fixed
                if fixed and _ == 0: fixed_cases[v][(interest, tuple(sorted(LABEL[c] for c in cards)))] += 1
                warn = bool(cards) and all(cs[c] < CALM_MAJORITY for c in cards)
                R['warn'] += warn
                K = R['kind'][kind]; K['n'] += 1; K['fixed'] += fixed; K['warn'] += warn
                for c in cards:
                    R['cards'][c] += 1; R['crowd'].append(100 - cs[c]); R['few'] += c in SMALL

print('체급(일평균 외지인+외국인):', ' · '.join(f'{LABEL[s]} {scale[s] / 1e4:.1f}만' for s in BY_SCALE))
print(f'창 {len(windows)}개 × 관심사 {len(INTERESTS)} × {DRAWS}회\n')
rows = []
for v in VARIANTS:
    R = res[v]; total = sum(R['cards'].values())
    top = max(R['cards'], key=R['cards'].get)
    row = {
        'variant': v,
        'big3_card_pct': round(100 * sum(R['cards'][s] for s in largest(LARGE)) / total, 1),
        'max_region': LABEL[top], 'max_region_pct': round(100 * R['cards'][top] / total, 1),
        'card_crowded_pct_mean': round(st.mean(R['crowd']), 1),
        'few_visitors_line_pct': round(100 * R['few'] / total, 1),
        'fixed_pair_pct': round(100 * R['fixed'] / R['n'], 1),
        'date_notice_pct': round(100 * R['warn'] / R['n'], 1),
        'exclusion_levels': {str(k): round(100 * c / R['n'], 1) for k, c in sorted(R['level'].items(), key=str)},
        'by_window': {k: {'fixed_pair_pct': round(100 * K['fixed'] / K['n'], 1), 'date_notice_pct': round(100 * K['warn'] / K['n'], 1)}
                      for k, K in R['kind'].items()},
        'region_pct': {LABEL[s]: round(100 * R['cards'][s] / total, 1) for s in BY_SCALE},
    }
    rows.append(row)
    print(f"{v:5s} 상위3 {row['big3_card_pct']}% · 최대 {row['max_region']} {row['max_region_pct']}% · 카드 붐빔 {row['card_crowded_pct_mean']}% · "
          f"방문 적은 편 줄 {row['few_visitors_line_pct']}% · 조합 굳음 {row['fixed_pair_pct']}% · 날짜 안내 {row['date_notice_pct']}%")
    print(f"      제외 단계 {row['exclusion_levels']} · 창별 {row['by_window']}")
    print('      지역별 ' + ' · '.join(f'{k} {p}' for k, p in row['region_pct'].items()))
    print('      굳은 조합(창 수) ' + ' · '.join(f'{i}:{"+".join(p)} {c}' for (i, p), c in fixed_cases[v].most_common(8)))

with io.open(os.path.join(OUT, 'variants.csv'), 'w', encoding='utf-8-sig', newline='') as f:
    wr = csv.writer(f); wr.writerow(['variant', 'big3_card_pct', 'max_region', 'max_region_pct', 'card_crowded_pct_mean',
                                     'few_visitors_line_pct', 'fixed_pair_pct', 'date_notice_pct'])
    for r in rows: wr.writerow([r[k] for k in ('variant', 'big3_card_pct', 'max_region', 'max_region_pct', 'card_crowded_pct_mean',
                                                'few_visitors_line_pct', 'fixed_pair_pct', 'date_notice_pct')])
json.dump({'rows': rows, 'windows': len(windows), 'draws_per_case': DRAWS, 'seed': SEED,
           'fixed_cases': {v: [[i, list(p), c] for (i, p), c in fixed_cases[v].most_common()] for v in VARIANTS}},
          io.open(os.path.join(OUT, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(f'\n결과 -> {OUT}')
