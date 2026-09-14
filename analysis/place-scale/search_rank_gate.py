# -*- coding: utf-8 -*-
"""검색순위로 만든 규모 등급 — 실험 2~5 (서귀포시 1개 지역). search_rank.py(실험 1)의 결과를 읽는다.

  실험 2  검색건수 분포 · 분류별 표본
  실험 3  검색건수 vs 중심 관광지 순서 vs 연관 목록 등장 빈도
  실험 4  검색건수 그룹별 집중률 — "작은 곳인데 자기 기준으로 붐빔"
  실험 5  규모 문(후보 등급 ≤ 원래 장소 등급)을 PLACE OFF에 걸었을 때 — 경계 3종 × 미상 처리 2종
          + 비교군: 검색순위 없이 연관 빈도로 같은 문을 걸었을 때

⚠️ 검색건수는 방문 수가 아니다. 순위(상대 서열)로만 쓴다.
⚠️ 검색순위에 못 이은 장소를 "검색이 적은 곳"으로 두지 않는다 — 등급은 "미상"이고, 문은 두 방식으로만 잰다
     미상 통과: 한쪽이라도 미상이면 문을 걸지 않는다
     미상 후보 제외: 원래 장소 등급을 알면 미상 후보를 뺀다 (원래 장소가 미상이면 문 없음)
⚠️ 이름 매칭은 전부 서비스의 PlaceNameMatcher다 (검색순위 → SearchRankMatch.java, 연관 관광지 → NameLink.java).
⚠️ 코스 중복 제외(exclude)는 재현하지 않는다.
⚠️ 검증용이다. 서비스는 이 파일을 읽지 않고, 이 파일은 서비스 코드를 바꾸지 않는다.

실행: search_rank.py를 먼저 돌린 뒤, 백엔드를 실데이터 모드로 띄운 채
      python analysis/place-scale/search_rank_gate.py
"""
import datetime, io, json, math, os, random, re, statistics as st, subprocess, sys, tempfile, time, urllib.error, urllib.request
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')
random.seed(20260914)
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
KEY = re.search(r'service-key:\s*"([^"]+)"',
    io.open(os.path.join(ROOT, 'backend/src/main/resources/application-local.yml'), encoding='utf-8').read()).group(1)
KTO = 'https://apis.data.go.kr/B551011'
COMMON = f'?serviceKey={KEY}&MobileOS=ETC&MobileApp=PEAKOFF&_type=json'
API = os.environ.get('PEAKOFF_API', 'http://localhost:8080/api')
WORK = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank')
CLASSES = os.path.join(ROOT, 'backend/build/classes/java/main')

SLUG, AREA, SIGNGU, REGN, LSIG = 'seogwipo', '50', '50130', '50', '130'
ANNOUNCE = {'HS', 'NA', 'VE', 'LS', 'EX', 'EV'}
MIN_GAIN = 5; MAX_KM = 15.0; PENALTY_PER_KM = 5.0; W_Q = 70; W_P = 30      # AlternativeStandard · RecommendationScorer · ScoreWeights.DEFAULT
CROWDED_BELOW = 35; QUIET_FROM = 65; POOL = 3; BIAS = 1.2; LIMIT = 3       # CongestionLevel · WeightedPicker · AlternativeSheet
SIMS = 40
BOUNDS = [('상위20·중40·하40', .20, .60), ('상위10·중40·하50', .10, .50), ('33·33·33', 1 / 3, 2 / 3)]
RANK = {'S': 0, 'M': 1, 'L': 2}

# ── 도구 ───────────────────────────────────────────────────────────────
def with_retry(fn, attempts=3):
    for i in range(attempts):
        try: return fn()
        except urllib.error.HTTPError: raise
        except (TimeoutError, urllib.error.URLError, ConnectionError):
            if i == attempts - 1: raise
            time.sleep(5 * (i + 1))

def kto(path, q):
    body = with_retry(lambda: json.loads(urllib.request.urlopen(f'{KTO}/{path}{COMMON}{q}', timeout=90).read().decode('utf-8'))['response']['body'])
    it = (body.get('items') or {}); it = it.get('item') if isinstance(it, dict) else None
    return it or []

def api_get(path):
    return with_retry(lambda: json.loads(urllib.request.urlopen(API + path, timeout=180).read().decode('utf-8'))['data'])

def api_post(path, payload):
    def send():
        req = urllib.request.Request(API + path, data=json.dumps(payload).encode('utf-8'),
                                     headers={'Content-Type': 'application/json'}, method='POST')
        return json.loads(urllib.request.urlopen(req, timeout=180).read().decode('utf-8'))['data']
    return with_retry(send)

def quietness_on(date, ids):
    out = {}
    def chunk(part):
        try:
            data = api_post('/courses/diagnose', {'region': SLUG, 'startDate': date, 'nights': 0,
                            'slots': [{'day': 1, 'order': i + 1, 'placeId': p} for i, p in enumerate(part)]})
        except urllib.error.HTTPError:
            if len(part) > 1: chunk(part[:len(part) // 2]); chunk(part[len(part) // 2:])
            return
        for s in data['slots']:
            if s.get('quietness') is not None: out[s['place']['id']] = s['quietness']
    for i in range(0, len(ids), 50): chunk(ids[i:i + 50])
    return out

def name_link(candidates, queries, tag):
    paths = [os.path.join(WORK, f'{tag}-{k}.txt') for k in ('cand', 'query', 'out')]
    io.open(paths[0], 'w', encoding='utf-8').write('\n'.join(candidates) + '\n')
    io.open(paths[1], 'w', encoding='utf-8').write('\n'.join(queries) + '\n')
    subprocess.run(['java', '-Dfile.encoding=UTF-8', '-cp', CLASSES, os.path.join(HERE, 'NameLink.java'), *paths], check=True)
    return {q: h for q, h in (line.rstrip('\n').split('\t') for line in io.open(paths[2], encoding='utf-8') if line.strip())}

def km(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0]); dl = math.radians(b[1] - a[1])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))

def half_up(x): return int(math.floor(x + 0.5))                                   # Math.round
def rec(q, d): return half_up((q * W_Q + half_up(max(0.0, min(100.0, 100.0 - d * PENALTY_PER_KM))) * W_P) / 100)

VE_SCENIC = {'VE01', 'VE03'}; VE_CULTURE = {'VE07', 'VE06', 'VE12'}; VE_NOT_TOURABLE = {'VE05', 'VE09', 'VE10'}
def compatible(o, c):                                                              # PlaceCategories.compatible
    if c['c1'] == 'VE' and c['c2'] in VE_NOT_TOURABLE: return False
    f, t = o['c1'], c['c1']
    if f == 'HS': return t == 'HS' or (t == 'VE' and c['c2'] in VE_CULTURE)
    if f == 'NA': return t == 'NA' or (t == 'VE' and c['c2'] in VE_SCENIC)
    if f == 'VE':
        if t == 'VE': return True
        if o['c2'] in VE_SCENIC: return t == 'NA'
        if o['c2'] in VE_CULTURE: return t == 'HS'
        return False
    return f == t

def weighted_pick(pool):                                                           # WeightedPicker.pick
    top = sorted(pool, key=lambda x: -x[0])[:POOL]
    weights = [max(x[0], 1) ** BIAS for x in top]
    roll = random.random() * sum(weights)
    for x, w in zip(top, weights):
        roll -= w
        if roll <= 0: return x
    return top[-1]

def service_draw(related, regional):                                               # KtoRecommendationProvider.findAlternatives
    drawn = []
    for pool in (related, regional):
        if pool and len(drawn) < LIMIT: drawn.append(weighted_pick(pool))
    rest = [x for x in related + regional if x not in drawn]
    while len(drawn) < LIMIT and rest:
        picked = weighted_pick(rest); drawn.append(picked); rest.remove(picked)
    return drawn

def q(v, f):
    v = sorted(v); return v[min(len(v) - 1, max(0, round(f * (len(v) - 1))))] if v else None
def pct(n, d): return f'{100 * n / d:.1f}%' if d else '-'
def avg_ranks(v):
    order = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]: j += 1
        for k in range(i, j + 1): r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r
def spearman(x, y):
    if len(x) < 3: return float('nan')
    a, b = avg_ranks(x), avg_ranks(y); ma, mb = st.mean(a), st.mean(b)
    num = sum((p - ma) * (s - mb) for p, s in zip(a, b)); den = math.sqrt(sum((p - ma) ** 2 for p in a) * sum((s - mb) ** 2 for s in b))
    return num / den if den else float('nan')
def kendall(x, y):
    c = d = tx = ty = 0
    for i in range(len(x)):
        for j in range(i + 1, len(x)):
            a = (x[i] > x[j]) - (x[i] < x[j]); b = (y[i] > y[j]) - (y[i] < y[j])
            if a == 0 and b == 0: continue
            if a == 0: tx += 1
            elif b == 0: ty += 1
            elif a == b: c += 1
            else: d += 1
    den = math.sqrt((c + d + tx) * (c + d + ty))
    return (c - d) / den if den else float('nan')
def gini(v):
    v = sorted(v); n = len(v)
    return sum((2 * (i + 1) - n - 1) * x for i, x in enumerate(v)) / (n * sum(v)) if v else float('nan')
def dist5(v): return f'최소 {q(v, 0)} · p10 {q(v, .1)} · p25 {q(v, .25)} · 중앙 {q(v, .5)} · p75 {q(v, .75)} · p90 {q(v, .9)} · 최대 {q(v, 1)}'

def grade_table(order, top, mid):
    """고정 등급표 — 지역 전체를 한 번 줄 세워 자른다. 요청마다 후보끼리 다시 재지 않는다."""
    n = len(order); a, b = math.ceil(top * n), math.ceil(mid * n)
    return {p: ('L' if i < a else 'M' if i < b else 'S') for i, p in enumerate(order)}

# ── 자료 ───────────────────────────────────────────────────────────────
today = datetime.date.today()
E = json.load(io.open(os.path.join(WORK, 'exp1.json'), encoding='utf-8'))
ranks, status = E['ranks'], E['status']

catalog = {}
for it in kto('KorService2/areaBasedList2', f'&numOfRows=5000&pageNo=1&arrange=A&lDongRegnCd={REGN}&lDongSignguCd={LSIG}'):
    cid, title = str(it.get('contentid', '')).strip(), (it.get('title') or '').strip()
    try: x, y = float(it.get('mapx')), float(it.get('mapy'))
    except (TypeError, ValueError): continue
    c1 = (it.get('lclsSystm1') or '').strip()
    if not cid or not title or not c1 or not (33.0 <= y <= 38.7 and 124.5 <= x <= 132.0): continue
    catalog[cid] = {'name': title, 'xy': (y, x), 'c1': c1, 'c2': (it.get('lclsSystm2') or '').strip()}
by_name = {}
for pid, p in catalog.items(): by_name.setdefault(p['name'], pid)                  # RegionCatalog.byName — 먼저 온 것
linked = [pid for pid in catalog if status.get(pid) == 'linked']
targets = [p for p in linked if catalog[p]['c1'] in ANNOUNCE]

search = {}                                                                        # pid → (검색건수, 행 이름, 데이터랩 중분류, 붙은 행 수)
for pid, rows in E['fwd_hits'].items():
    if pid not in catalog or status.get(pid) != 'linked': continue
    best = max((ranks[r] for r in rows), key=lambda r: r['count'])                 # 여러 행이 붙으면 검색건수가 가장 큰 행
    search[pid] = (best['count'], best['name'], best['mid'], len(rows))
G = sorted(search, key=lambda p: -search[p][0])
GRADES = {label: grade_table(G, top, mid) for label, top, mid in BOUNDS}
print(f'카탈로그 {len(catalog)} · 집중률에 이어진 장소 {len(linked)} (자료 없음 안내 분류 {len(targets)}) · 검색순위에 이어진 장소 {len(G)}'
      f' (자료 없음 안내 분류 {sum(p in search for p in targets)})')

# ── 실험 2 ─────────────────────────────────────────────────────────────
counts = [search[p][0] for p in G]
print('\n' + '=' * 100 + '\n[실험 2] 검색건수 분포 — 집중률에 이어지고 검색순위에도 이어진 장소')
print(f'  (a) n={len(counts)} · {dist5(counts)}')
print(f'      최대/최소 {max(counts) / min(counts):.0f}배 · p90/p10 {q(counts, .9) / q(counts, .1):.1f}배 · p75/p25 {q(counts, .75) / q(counts, .25):.1f}배')
top10 = sum(sorted(counts, reverse=True)[:math.ceil(len(counts) * .1)]) / sum(counts)
top20 = sum(sorted(counts, reverse=True)[:math.ceil(len(counts) * .2)]) / sum(counts)
print(f'  (c) 상위 10% 장소가 검색건수 합의 {100 * top10:.1f}% · 상위 20%가 {100 * top20:.1f}% · 지니 {gini(counts):.2f}')
for label, g in GRADES.items():
    cut = {k: [search[p][0] for p in G if g[p] == k] for k in 'LMS'}
    print(f'      등급 {label}: 대형 {len(cut["L"])}곳 (≥{min(cut["L"])}) · 중형 {len(cut["M"])}곳 ({min(cut["M"])}~{max(cut["M"])}) · 소형 {len(cut["S"])}곳 (≤{max(cut["S"])})')
by_mid = Counter(search[p][2] for p in G); by_c1 = Counter(catalog[p]['c1'] for p in G)
print(f'  (b) 데이터랩 중분류별 표본 {dict(by_mid.most_common())} → 5곳 미만 {sum(v < 5 for v in by_mid.values())}개')
print(f'      우리 대분류별 표본   {dict(by_c1.most_common())} → 5곳 미만 {sum(v < 5 for v in by_c1.values())}개')
sq = lambda s: re.sub(r'[\s\[\]\(\)·‧]', '', s).lower()
odd = [(catalog[p]['name'], search[p][1], search[p][0]) for p in G
       if sq(search[p][1]) not in sq(catalog[p]['name']) and sq(catalog[p]['name']) not in sq(search[p][1])]
print(f'  ※ 눈으로 볼 연결 (고른 행 이름과 장소 이름이 서로 품지 않음) {len(odd)}건: ' + '; '.join(f'{a} ← {b}({c})' for a, b, c in odd))
print(f'  ※ 행이 여럿 붙어 최댓값을 쓴 장소 {sum(search[p][3] > 1 for p in G)}곳')

# ── 실험 3 ─────────────────────────────────────────────────────────────
reps = api_get(f'/places?region={SLUG}&limit=100')
hub = {p['id']: i + 1 for i, p in enumerate(reps)}
rel_rows = kto('TarRlteTarService1/areaBasedList1', f'&numOfRows=20000&pageNo=1&baseYm=202504&areaCd={AREA}&signguCd={SIGNGU}')
grouped = defaultdict(list)
for it in rel_rows:                                                                # KtoRelatedClient.fetch
    o, r = (it.get('tAtsNm') or '').strip(), (it.get('rlteTatsNm') or '').strip()
    if o and r and str(it.get('rlteSignguCd', '')).strip() == SIGNGU: grouped[o].append(it)
def rank_of(it):
    try: return int(it.get('rlteRank'))
    except (TypeError, ValueError): return 10 ** 9
related_by = {o: list(dict.fromkeys(it['rlteTatsNm'].strip() for it in sorted(rows, key=rank_of))) for o, rows in grouped.items()}
all_rel_names = sorted({n for names in related_by.values() for n in names})
resolve = name_link(list(by_name), all_rel_names, 'related-to-catalog')           # NameIndex.resolve
origin_link = name_link(list(related_by), sorted({catalog[p]['name'] for p in linked}), 'origin-to-related')
freq = Counter()
for o, names in related_by.items():
    for pid in {by_name.get(resolve.get(n, '')) for n in names} - {None}: freq[pid] += 1

print('\n' + '=' * 100 + '\n[실험 3] 검색건수 vs 중심 관광지 순서(서비스가 이은 대표 관광지 목록) vs 연관 목록 등장 빈도(서비스 매처)')
print(f'  신호 커버리지 (자료 없음 안내 분류 {len(targets)}곳): 검색건수 {pct(sum(p in search for p in targets), len(targets))}'
      f' · 중심 순서 {pct(sum(p in hub for p in targets), len(targets))} · 연관 등장 {pct(sum(freq[p] > 0 for p in targets), len(targets))}'
      f' · 중심∪연관 {pct(sum(p in hub or freq[p] > 0 for p in targets), len(targets))}'
      f' · 셋 중 하나라도 {pct(sum(p in search or p in hub or freq[p] > 0 for p in targets), len(targets))}')
print(f'      검색만 있는 곳 {sum(p in search and p not in hub and not freq[p] for p in targets)} · 연관·중심만 있는 곳 {sum(p not in search and (p in hub or freq[p] > 0) for p in targets)}')
both_h = [p for p in G if p in hub]
print(f'  (a) 순위상관 (+면 같은 방향, 중심 순서는 부호를 뒤집어 "앞일수록 큼"으로 맞춤)')
print(f'      검색 vs 중심 순서   n={len(both_h):3d} · 스피어만 {spearman([search[p][0] for p in both_h], [-hub[p] for p in both_h]):+.3f}'
      f' · 켄달 {kendall([search[p][0] for p in both_h], [-hub[p] for p in both_h]):+.3f}')
print(f'      검색 vs 연관 빈도   n={len(G):3d} · 스피어만 {spearman(counts, [freq[p] for p in G]):+.3f} · 켄달 {kendall(counts, [freq[p] for p in G]):+.3f}'
      f'  (빈도 0 포함) │ 빈도>0만 n={sum(freq[p] > 0 for p in G)} 스피어만 {spearman([search[p][0] for p in G if freq[p]], [freq[p] for p in G if freq[p]]):+.3f}')
hf = [p for p in linked if p in hub]
print(f'      중심 순서 vs 연관 빈도 n={len(hf):3d} · 스피어만 {spearman([-hub[p] for p in hf], [freq[p] for p in hf]):+.3f}')
fv = [freq[p] for p in linked if freq[p] > 0]
print(f'      연관 빈도 값의 해상도: 서로 다른 값 {len(set(fv))}개 / {len(fv)}곳 · 검색건수 서로 다른 값 {len(set(counts))}개 / {len(counts)}곳')
known, unknown = [search[p][0] for p in G if p in hub], [search[p][0] for p in G if p not in hub]
print(f'  (b) 중심 순서를 아는 곳 n={len(known)} · {dist5(known)}')
print(f'      모르는 곳       n={len(unknown)} · {dist5(unknown)}')
for label, g in GRADES.items():
    print(f'      등급 {label} — 중심 모르는 곳의 등급: {dict(Counter(g[p] for p in G if p not in hub))} · 아는 곳: {dict(Counter(g[p] for p in G if p in hub))}')
hub_top = [p for p in sorted(hub, key=hub.get) if p in search][:20]
srch_top = [p for p in G if p in hub][:20]
print(f'  (c) 둘 다 있는 {len(both_h)}곳 안에서 중심 상위 20 ∩ 검색 상위 20 = {len(set(hub_top) & set(srch_top))}곳')
print(f'      검색 상위 20(전체)이 중심 목록에 든 수 {sum(p in hub for p in G[:20])}')

# ── 한적도 (창 전체) ────────────────────────────────────────────────────
cache_path = os.path.join(WORK, f'quiet-{today.isoformat()}.json')
if os.path.exists(cache_path):
    cached = json.load(io.open(cache_path, encoding='utf-8')); dates, quiet = cached['dates'], cached['quiet']
else:
    cn = kto('TatsCnctrRateService/tatsCnctrRatedList', f'&numOfRows=10000&pageNo=1&areaCd={AREA}&signguCd={SIGNGU}')
    dates = sorted({f'{d[:4]}-{d[4:6]}-{d[6:8]}' for d in (str(it['baseYmd']).strip() for it in cn) if d >= today.strftime('%Y%m%d')})
    quiet = defaultdict(dict)
    for d in dates:
        for pid, value in quietness_on(d, linked).items(): quiet[pid][d] = value
    json.dump({'dates': dates, 'quiet': quiet}, io.open(cache_path, 'w', encoding='utf-8'))
quiet = defaultdict(dict, quiet)
print(f'\n예측 창 {dates[0]} ~ {dates[-1]} ({len(dates)}일) · 한적도 칸 {sum(len(v) for v in quiet.values())}')

# ── 실험 4 ─────────────────────────────────────────────────────────────
conc = {p: 100 - st.mean(quiet[p].values()) for p in linked if quiet[p]}
print('\n' + '=' * 100 + '\n[실험 4] 검색건수와 집중률 — 30일 평균 집중률 ≈ 100 − 평균 한적도 (한적도가 정수라 ±0.5 근사)')
xs = [p for p in G if p in conc]
print(f'  검색건수 vs 30일 평균 집중률  n={len(xs)} · 스피어만 {spearman([search[p][0] for p in xs], [conc[p] for p in xs]):+.3f}'
      f' · 켄달 {kendall([search[p][0] for p in xs], [conc[p] for p in xs]):+.3f}')
def group_line(name, ps):
    cells_ = [v for p in ps for v in quiet[p].values()]
    cs = [conc[p] for p in ps if p in conc]
    return (f'  {name:12s} n={len(ps):3d} · 평균 집중률 평균 {st.mean(cs):5.1f} · 중앙 {st.median(cs):5.1f}'
            f' · 붐빔 칸 {pct(sum(v < CROWDED_BELOW for v in cells_), len(cells_))} · 한적 칸 {pct(sum(v >= QUIET_FROM for v in cells_), len(cells_))}')
for label, g in GRADES.items():
    print(f'  (a) 등급 {label}')
    for k, name in (('L', '대형'), ('M', '중형'), ('S', '소형')): print('  ' + group_line(name, [p for p in xs if g[p] == k]))
print('  ' + group_line('검색 미상', [p for p in targets if p not in search and p in conc]))
print('  (b) "작은 곳인데 자기 기준으로 붐빔" — 소형 등급 중 30일 평균 집중률 ≥ 65 (평균 한적도 < 35)')
crowded_cells = [(p, d) for p in linked for d, v in quiet[p].items() if v < CROWDED_BELOW]
for label, g in GRADES.items():
    small = [p for p in xs if g[p] == 'S']; hot = [p for p in small if conc[p] >= 100 - CROWDED_BELOW]
    print(f'      {label}: 소형 {len(small)}곳 중 {len(hot)}곳 ({pct(len(hot), len(small))}) · 붐빔 칸 {len(crowded_cells)} 중 원래 장소가 소형 '
          f'{pct(sum(g.get(p) == "S" for p, _ in crowded_cells), len(crowded_cells))}')
    if label == BOUNDS[0][0]:
        print('        ' + ', '.join(f'{catalog[p]["name"]}(검색 {search[p][0]}, 집중률 {conc[p]:.0f})' for p in sorted(hot, key=lambda p: -conc[p])))

# ── 실험 5 ─────────────────────────────────────────────────────────────
near = {o: [(c, km(catalog[o]['xy'], catalog[c]['xy'])) for c in linked                                    # 카탈로그 순서 그대로
            if c != o and compatible(catalog[o], catalog[c]) and km(catalog[o]['xy'], catalog[c]['xy']) <= MAX_KM] for o in linked}
rel_static = {}
for o in linked:
    out, taken, oname = [], set(), origin_link.get(catalog[o]['name'], '')
    for n in (related_by.get(oname, []) if oname else []):
        c = by_name.get(resolve.get(n, ''))
        if c is None or c == o or c in taken: continue
        taken.add(c)                                                                # alreadyTaken — 분류 검사보다 앞
        if not compatible(catalog[o], catalog[c]): continue
        dist = km(catalog[o]['xy'], catalog[c]['xy'])
        if dist <= MAX_KM: out.append((c, dist))
    rel_static[o] = out

cells = []
for d in dates:
    for o in linked:
        oq = quiet[o].get(d)
        if oq is None or oq >= CROWDED_BELOW: continue
        rel = [(rec(quiet[c][d], dist), c, quiet[c][d], dist) for c, dist in rel_static[o] if d in quiet[c] and quiet[c][d] - oq >= MIN_GAIN]
        ids = {x[1] for x in rel}
        reg = [(rec(quiet[c][d], dist), c, quiet[c][d], dist) for c, dist in near[o]
               if d in quiet[c] and quiet[c][d] - oq >= MIN_GAIN and c not in ids]
        cells.append((o, d, oq, rel, reg))

def simulate(g, mode):
    allowed = (lambda o, c: True) if g is None else \
        (lambda o, c: g.get(o) is None or (mode == 'pass' if g.get(c) is None else RANK[g[c]] <= RANK[g[o]]))
    m = Counter(); fixed = {'all': [], 'n3': [], 'first3': []}; expo = Counter(); pairs = Counter(); gain = []; dist = []; score = []
    for o, d, oq, rel, reg in cells:
        rel2 = [x for x in rel if allowed(o, x[1])]; reg2 = [x for x in reg if allowed(o, x[1])]
        n = len(rel2) + len(reg2); m['cells'] += 1; m['any'] += n > 0; m['full'] += n >= LIMIT
        if n == 0: continue
        firsts = Counter()
        for _ in range(SIMS):
            drawn = service_draw(rel2, reg2); firsts[drawn[0][1]] += 1
            for s, c, qc, dd in drawn:
                expo[c] += 1; pairs[(o, c)] += 1; gain.append(qc - oq); dist.append(dd); score.append(s)
        rate = max(firsts.values()) / SIMS
        fixed['all'].append(rate)
        if n >= LIMIT: fixed['n3'].append(rate)
        if len(rel2 or reg2) >= POOL: fixed['first3'].append(rate)                 # 첫 자리를 채우는 출처의 풀이 3곳 이상
    return {'m': m, 'fixed': fixed, 'expo': expo, 'pairs': pairs, 'gain': gain, 'dist': dist, 'score': score}

def pair_stats(pairs, g):
    total = sum(pairs.values())
    both = {k: v for k, v in pairs.items() if k[0] in g and k[1] in g}
    nb = sum(both.values())
    up = sum(v for (o, c), v in both.items() if RANK[g[c]] > RANK[g[o]])
    s2l = sum(v for (o, c), v in both.items() if g[o] == 'S' and g[c] == 'L')
    u2l = sum(v for (o, c), v in pairs.items() if o not in g and g.get(c) == 'L')
    unk = sum(v for (o, c), v in pairs.items() if c not in g)
    return (f'노출 {total} · 둘 다 등급 앎 {pct(nb, total)} → 등급 역전 {pct(up, nb)}'
            f' · 소형→대형 {pct(s2l, total)} · 미상 원래 장소→대형 {pct(u2l, total)} · 보여준 후보 중 미상 {pct(unk, total)}')

def search_stats(pairs):
    more = sum(v for (o, c), v in pairs.items() if o in search and c in search and search[c][0] > search[o][0])
    nsc = sum(v for (o, c), v in pairs.items() if o in search and c in search)
    ratios = sorted(search[c][0] / search[o][0] for (o, c), v in pairs.items() if o in search and c in search for _ in range(v))
    return f'[공통 잣대] 둘 다 검색건수 있는 노출 중 검색 더 많은 곳으로 {pct(more, nsc)} (배율 중앙 {q(ratios, .5):.2f})'

def line5(name, r, g, extra=''):
    m, f, expo = r['m'], r['fixed'], r['expo']; total = sum(expo.values())
    top5 = sum(v for _, v in expo.most_common(5)) / total if total else 0
    fx = lambda v: f'{100 * st.mean(v):.1f}% ({len(v)}칸)' if v else '-'
    return (f'  {name}\n'
            f'    (a) 후보 남음 {pct(m["any"], m["cells"])} · 3곳 채움 {pct(m["full"], m["cells"])}'
            f' │ (b) 1등 고정률 전체 {fx(f["all"])} · 후보 3+ {fx(f["n3"])} · 첫 자리 풀 3+ {fx(f["first3"])}\n'
            f'    분산  보여준 서로 다른 장소 {len(expo)} · 상위 5곳이 노출의 {100 * top5:.1f}%'
            f' │ 품질  한적도 개선 중앙 {q(r["gain"], .5)} · 거리 중앙 {q(r["dist"], .5):.1f}km · 추천도 중앙 {q(r["score"], .5)}\n'
            f'    (c) {pair_stats(r["pairs"], g)}\n'
            f'    {search_stats(r["pairs"])}' + extra)

print('\n' + '=' * 100 + f'\n[실험 5] 규모 문 시뮬레이션 — 붐빔 칸 {len(cells)} (장소×날짜) · 칸마다 {SIMS}번 뽑기')
print(f'  연관 출처가 있는 칸 {pct(sum(bool(c[3]) for c in cells), len(cells))} · 원래 장소가 기준 이름으로 연관 응답에 이어진 비율'
      f' {pct(sum(bool(origin_link.get(catalog[o]["name"])) for o in linked), len(linked))}')

rev = {}
for line in io.open(os.path.join(WORK, 'reverse.tsv'), encoding='utf-8'):
    if line.strip():
        parts = line.rstrip('\n').split('\t'); rev[parts[0]] = parts[1]
count_by_name = {r['name']: r['count'] for r in ranks}
unk_cells = Counter(o for o, *_ in cells if o not in search)
print(f'  원래 장소가 검색 미상인 붐빔 칸 {sum(unk_cells.values())} ({pct(sum(unk_cells.values()), len(cells))}) — 장소 {len(unk_cells)}곳, 칸 많은 순')
for o, n in unk_cells.most_common(15):
    r = rev.get(o, '')
    print(f'    {catalog[o]["name"]} ({catalog[o]["c1"]}) 칸 {n} · 중심 순서 {hub.get(o, "-")} · 연관 빈도 {freq[o]}'
          f' · 반대 방향으로 붙는 검색 행 {r + " (" + str(count_by_name[r]) + ")" if r else "-"}')

base = simulate(None, None)
summary = {'base': base}
for label, top, mid in BOUNDS:
    g = GRADES[label]
    dist_d = Counter(g.get(o, '?') for o, *_ in cells)
    print(f'\n  ── 경계 {label} ── (d) 붐빔 칸의 원래 장소 등급: 대형 {pct(dist_d["L"], len(cells))} · 중형 {pct(dist_d["M"], len(cells))}'
          f' · 소형 {pct(dist_d["S"], len(cells))} · 미상 {pct(dist_d["?"], len(cells))}')
    s2l_cells = sum(any(g.get(o) == 'S' and g.get(x[1]) == 'L' for x in rel + reg) for o, d, oq, rel, reg in cells)
    print(f'  (c) 문 없이 자격 후보 풀에 "소형 → 대형"이 들어 있는 칸 {s2l_cells} ({pct(s2l_cells, len(cells))})')
    print(line5('G0 문 없음(지금)', base, g))
    for mode, mname in (('pass', '미상 통과'), ('exclude', '미상 후보 제외')):
        print(line5(f'문 · {mname}', simulate(g, mode), g))

# 비교군 — 검색순위 없이, 이미 부르는 연관 빈도로 같은 문을 걸면
F = sorted([p for p in linked if freq[p] > 0], key=lambda p: -freq[p])
label0 = BOUNDS[0][0]
fg = grade_table(F, BOUNDS[0][1], BOUNDS[0][2])
print(f'\n  ── 비교군: 연관 빈도 등급 ({label0}, 빈도>0 {len(F)}곳 · 빈도 0은 미상) ──')
print(f'  (d) 붐빔 칸의 원래 장소 등급: ' + ' · '.join(f'{k} {pct(v, len(cells))}' for k, v in Counter(fg.get(o, '?') for o, *_ in cells).items()))
for mode, mname in (('pass', '미상 통과'), ('exclude', '미상 후보 제외')):
    r = simulate(fg, mode)
    print(line5(f'연관 빈도 문 · {mname}', r, fg, extra=f'\n    [검색 등급으로 채점] {pair_stats(r["pairs"], GRADES[label0])}'))
