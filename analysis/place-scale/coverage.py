# -*- coding: utf-8 -*-
"""집중률 커버리지 · 예측 대상의 규모 편향 · 역방향 기준선 — 관문 8 설계 전 선행 확인.

  측정 1  커버리지      지역 카탈로그 중 집중률 예측에 "이어진" 장소 비율
  측정 2  규모 편향      예측 대상 vs 비대상의 대표 관광지 순서 · 연관 목록 등장 빈도
  측정 3  역방향 기준선  같은 붐빔 칸에서 (a) 서비스 뽑기 규칙 (b) 같은 후보 풀 균등 무작위
                         (c) 개선폭 조건 없이 근처 같은 분류 균등 무작위 — 그리고 실제 대안 API 표본

어디서 무엇을 가져오나
  - 공사 API 직접 (지역당 4회): 카탈로그 · 집중률 원자료(이름·날짜) · 연관 관광지 · 중심 관광지
  - 실행 중인 서버(실데이터 모드)
      진단 API       장소마다 이어졌나(PlaceNameMatcher 그대로) · 날짜별 한적도
      대표 관광지 API 서비스가 이은 중심 관광지의 순서 (이어지지 못한 이름은 건너뛰므로 순위 ≤ 순서)
      대안 API       실제 뽑기 결과 표본
    → 이름 매칭을 파이썬이 흉내 내지 않는다. 연관 목록 등장 빈도만 파이썬의 근사 매칭이다.

끝난 지역은 임시 폴더(peakoff-coverage)에 남겨 다시 돌릴 때 건너뛴다. 처음부터 재려면 그 폴더를 지운다.

⚠️ 검증용이다. 서비스는 이 파일을 읽지 않고, 이 파일은 서비스 코드를 바꾸지 않는다.
실행: 백엔드를 실데이터 모드로 띄운 뒤  python analysis/place-scale/coverage.py
      (다른 주소면 PEAKOFF_API=http://host:port/api)
"""
import datetime, io, json, math, os, random, re, statistics as st, sys, tempfile, time, urllib.error, urllib.request

sys.stdout.reconfigure(encoding='utf-8')
random.seed(20260914)
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
KEY = re.search(r'service-key:\s*"([^"]+)"',
    io.open(os.path.join(ROOT, 'backend/src/main/resources/application-local.yml'), encoding='utf-8').read()).group(1)
KTO = 'https://apis.data.go.kr/B551011'
COMMON = f'?serviceKey={KEY}&MobileOS=ETC&MobileApp=PEAKOFF&_type=json'
API = os.environ.get('PEAKOFF_API', 'http://localhost:8080/api')
CACHE = os.path.join(tempfile.gettempdir(), 'peakoff-coverage'); os.makedirs(CACHE, exist_ok=True)

# SupportedRegion 그대로: (슬러그, 이름, 법정동, 관광정보 법정동, 떼어낼 지역어)
REGIONS = [
    ('gyeongju', '경주', '4713000000', '4713000000', '경주'),
    ('jeju', '제주시', '5011000000', '5011000000', '제주'),
    ('seogwipo', '서귀포', '5013000000', '5013000000', '서귀포'),
    ('yeosu', '여수', '4613000000', '1213000000', '여수'),
    ('sokcho', '속초', '5121000000', '5121000000', '속초'),
    ('taean', '태안', '4482500000', '4482500000', '태안'),
    ('chuncheon', '춘천', '5111000000', '5111000000', '춘천'),
    ('gapyeong', '가평', '4182000000', '4182000000', '가평'),
    ('chungju', '충주', '4313000000', '4313000000', '충주'),
    ('tongyeong', '통영', '4822000000', '4822000000', '통영'),
    ('namwon', '남원', '5219000000', '5219000000', '남원'),
]

ANNOUNCE = {'HS', 'NA', 'VE', 'LS', 'EX', 'EV'}      # PlaceCategories.ANNOUNCE_MISSING — "자료 없음"을 말하는 분류
MIN_GAIN = 5; MAX_KM = 15.0; PENALTY_PER_KM = 5.0; W_Q = 0.7; W_P = 0.3
CROWDED_BELOW = 35; POOL = 3; BIAS = 1.2; LIMIT = 3  # 화면이 3개를 요청한다
SIMS = 40                                            # 붐빔 칸마다 뽑기를 몇 번 흉내 내나
LIVE_PER_REGION = 8                                  # 실제 대안 API 표본 수
TALLIES = ('algo', 'same_pool', 'no_gain', 'live')

VE_SCENIC = {'VE01', 'VE03'}; VE_CULTURE = {'VE07', 'VE06', 'VE12'}; VE_NOT_TOURABLE = {'VE05', 'VE09', 'VE10'}
def compatible(o, c):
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

def with_retry(fn, attempts=3):
    """서버·공사가 한 번 늦는다고 한 시간짜리 측정을 버리지 않는다. 세 번까지 기다렸다 다시 부른다."""
    for i in range(attempts):
        try:
            return fn()
        except urllib.error.HTTPError:
            raise                                   # 4xx/5xx는 기다려도 같다 — 부르는 쪽이 판단한다
        except (TimeoutError, urllib.error.URLError, ConnectionError):
            if i == attempts - 1: raise
            time.sleep(5 * (i + 1))

def kto(path, q):
    def fetch():
        return json.loads(urllib.request.urlopen(f'{KTO}/{path}{COMMON}{q}', timeout=90).read().decode('utf-8'))['response']['body']
    body = with_retry(fetch)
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

def norm(s, word):
    s = re.sub(r'\s+', '', re.sub(r'[\[\(].*?[\]\)]', '', s or '')).lower()
    for w in (word + '시', word + '군', word):
        if s.startswith(w) and len(s) - len(w) >= 2: return s[len(w):]
    return s

def km(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0]); dl = math.radians(b[1] - a[1])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))

def rec(q, d): return round(W_Q * q + W_P * max(0.0, min(100.0, 100.0 - d * PENALTY_PER_KM)))
def pct(n, d): return f'{100 * n / d:5.1f}%' if d else '   - '
def quart(values):
    v = sorted(values)
    if not v: return '자료 없음'
    q = lambda f: v[min(len(v) - 1, int(len(v) * f))]
    return f'p25 {q(.25)} · 중앙 {st.median(v):g} · p75 {q(.75)}'

def diagnose(slug, date, ids):
    """진단 API로 장소마다 (상태, 한적도). 상태: linked · not_linked · not_target · server_missing · timeout"""
    out = {}
    for i in range(0, len(ids), 50):
        out.update(diagnose_chunk(slug, date, ids[i:i + 50]))
    return out

def diagnose_chunk(slug, date, ids):
    payload = {'region': slug, 'startDate': date, 'nights': 0,
               'slots': [{'day': 1, 'order': i + 1, 'placeId': pid} for i, pid in enumerate(ids)]}
    try:
        data = api_post('/courses/diagnose', payload)
    except urllib.error.HTTPError:
        # 서버가 모르는 id가 섞이면 요청 전체가 거절된다 — 반씩 나눠 그 id만 떼어 낸다
        if len(ids) == 1: return {ids[0]: ('server_missing', None)}
        mid = len(ids) // 2
        return {**diagnose_chunk(slug, date, ids[:mid]), **diagnose_chunk(slug, date, ids[mid:])}
    except (TimeoutError, urllib.error.URLError, ConnectionError):
        # 세 번 기다려도 안 오면 그 묶음만 비운다. 몇 칸이 빠졌는지는 결과에 센다
        return {pid: ('timeout', None) for pid in ids}
    result = {}
    for slot in data['slots']:
        pid, gap = slot['place']['id'], slot.get('gap')
        if slot.get('quietness') is not None: result[pid] = ('linked', slot['quietness'])
        elif gap == 'DATE_OUT_OF_FORECAST': result[pid] = ('linked', None)
        elif gap == 'PLACE_NOT_FORECASTED': result[pid] = ('not_linked', None)
        else: result[pid] = ('not_target', None)
    return result

def weighted_pick(pool):
    """WeightedPicker.pick — 점수 내림차순 상위 3곳, 가중치 max(점수,1)^1.2"""
    top = sorted(pool, key=lambda x: -x[0])[:POOL]
    weights = [max(score, 1) ** BIAS for score, _ in top]
    roll = random.random() * sum(weights)
    for (score, c), w in zip(top, weights):
        roll -= w
        if roll <= 0: return (score, c)
    return top[-1]

def service_draw(related, regional):
    """KtoRecommendationProvider.findAlternatives — 출처마다 한 자리, 남은 자리는 합쳐 중복 없이"""
    drawn = []
    for pool in (related, regional):
        if pool and len(drawn) < LIMIT: drawn.append(weighted_pick(pool))
    rest = [x for x in related + regional if x not in drawn]
    while len(drawn) < LIMIT and rest:
        picked = weighted_pick(rest); drawn.append(picked); rest.remove(picked)
    return [c for _, c in drawn]

def new_tally(): return {'picks': 0, 'hub_known': 0, 'hub_rev': 0, 'freq_rev': 0, 'freq_tie': 0,
                         'known_freq_rev': 0, 'known_freq_tie': 0}

def tally(t, o, picks, rep, freq):
    for c in picks:
        t['picks'] += 1
        fc, fo = freq(c), freq(o)
        t['freq_rev'] += fc > fo; t['freq_tie'] += fc == fo
        if o in rep and c in rep:
            t['hub_known'] += 1; t['hub_rev'] += rep[c] < rep[o]
            t['known_freq_rev'] += fc > fo; t['known_freq_tie'] += fc == fo

def add(total, part):
    for k, v in part.items(): total[k] = total.get(k, 0) + v

def line3(name, t):
    return (f'{name:22s} 뽑힌 쌍 {t["picks"]:7d} · 중심 순서 아는 쌍 {pct(t["hub_known"], t["picks"])}'
            f' → 역방향 {pct(t["hub_rev"], t["hub_known"])}'
            f' │ 연관 빈도 역방향 {pct(t["freq_rev"], t["picks"])} (같음 {pct(t["freq_tie"], t["picks"])})'
            f' │ 중심 순서 아는 쌍만의 빈도 역방향 {pct(t["known_freq_rev"], t["hub_known"])}')

def measure_region(slug, label, legal, tour, word, today):
    area, signgu, regn, lsig = legal[:2], legal[:5], tour[:2], tour[2:5]

    catalog = {}
    for it in kto('KorService2/areaBasedList2', f'&numOfRows=5000&pageNo=1&arrange=A&lDongRegnCd={regn}&lDongSignguCd={lsig}'):
        cid, title = str(it.get('contentid', '')).strip(), (it.get('title') or '').strip()
        try: x, y = float(it.get('mapx')), float(it.get('mapy'))
        except (TypeError, ValueError): continue
        c1 = (it.get('lclsSystm1') or '').strip()
        if not cid or not title or not c1 or not (33.0 <= y <= 38.7 and 124.5 <= x <= 132.0): continue   # KtoPlaceClient.toPlace
        catalog[cid] = {'name': title, 'xy': (y, x), 'c1': c1, 'c2': (it.get('lclsSystm2') or '').strip()}

    cn_items = kto('TatsCnctrRateService/tatsCnctrRatedList', f'&numOfRows=10000&pageNo=1&areaCd={area}&signguCd={signgu}')
    cn_norms = {norm(it['tAtsNm'], word) for it in cn_items}
    dates = sorted({f'{d[:4]}-{d[4:6]}-{d[6:8]}' for d in (str(it['baseYmd']).strip() for it in cn_items)
                    if datetime.date(int(d[:4]), int(d[4:6]), int(d[6:8])) >= today})

    rel_by_base, freq_sets = {}, {}
    for it in kto('TarRlteTarService1/areaBasedList1', f'&numOfRows=20000&pageNo=1&baseYm=202504&areaCd={area}&signguCd={signgu}'):
        if str(it.get('rlteSignguCd', '')).strip() != signgu: continue
        b, r = norm(it['tAtsNm'], word), norm(it['rlteTatsNm'], word)
        rel_by_base.setdefault(b, set()).add(r)
        if it.get('rlteCtgryLclsNm') == '관광지': freq_sets.setdefault(r, set()).add(b)
    hub_count = len(kto('LocgoHubTarService1/areaBasedList1', f'&numOfRows=500&pageNo=1&baseYm=202504&areaCd={area}&signguCd={signgu}'))

    reps = api_get(f'/places?region={slug}&limit=100')
    rep = {p['id']: i + 1 for i, p in enumerate(reps)}
    key = {pid: norm(p['name'], word) for pid, p in catalog.items()}
    freq = lambda pid: len(freq_sets.get(key.get(pid), ()))
    lines = []

    # ── 측정 1 ─────────────────────────────────────────────────────────
    # 서비스의 예측 창에 들어 있는 날짜로 묻는다. 공사 원자료가 비면(여수처럼) 내일로 묻는다.
    probe_date = dates[1] if len(dates) > 1 else (dates[0] if dates else (today + datetime.timedelta(days=1)).isoformat())
    status = diagnose(slug, probe_date, list(catalog))
    state = lambda pid: status.get(pid, ('?',))[0]
    ann = [pid for pid, p in catalog.items() if p['c1'] in ANNOUNCE]
    ann_linked = [pid for pid in ann if state(pid) == 'linked']
    ann_unlinked = [pid for pid in ann if state(pid) == 'not_linked']
    similar = sum(1 for pid in ann_unlinked
                  if any(len(key[pid]) >= 2 and len(n) >= 2 and (key[pid] in n or n in key[pid]) for n in cn_norms))
    sh = [pid for pid, p in catalog.items() if p['c1'] == 'SH']
    all_linked = [pid for pid in catalog if state(pid) == 'linked']
    row = {'label': label, 'catalog': len(catalog), 'ann': len(ann), 'ann_linked': len(ann_linked),
           'unlinked': len(ann_unlinked), 'similar': similar, 'sh': len(sh), 'sh_linked': sum(state(p) == 'linked' for p in sh),
           'cn': len(cn_norms), 'all_linked': len(all_linked), 'missing': sum(state(p) == 'server_missing' for p in catalog),
           'timeout': sum(state(p) == 'timeout' for p in catalog), 'hub': hub_count, 'reps': len(reps),
           'dates': len(dates), 'probe_date': probe_date}
    lines.append(f'  측정1 카탈로그 {row["catalog"]} · 자료 없음 안내 분류 {row["ann"]} → 이어짐 {row["ann_linked"]} ({pct(row["ann_linked"], row["ann"])})'
                 f' · 못 이음 {row["unlinked"]} (응답에 비슷한 이름 있음 {similar}) · 쇼핑 {row["sh_linked"]}/{row["sh"]}'
                 f' · 집중률 응답 이름 {row["cn"]} (창 {row["dates"]}일) · 서버가 모르는 id {row["missing"]} · 시간 초과 {row["timeout"]}')

    # ── 측정 2 ─────────────────────────────────────────────────────────
    m2 = {'t_hub': [rep[p] for p in ann_linked if p in rep], 'n_hub': [rep[p] for p in ann_unlinked if p in rep],
          't_n': len(ann_linked), 'n_n': len(ann_unlinked),
          't_freq': [freq(p) for p in ann_linked if freq(p)], 'n_freq': [freq(p) for p in ann_unlinked if freq(p)]}
    lines.append(f'  측정2 대표 관광지로 이어진 비율  대상 {pct(len(m2["t_hub"]), m2["t_n"])} vs 비대상 {pct(len(m2["n_hub"]), m2["n_n"])}'
                 f' │ 순서  대상 {quart(m2["t_hub"])} / 비대상 {quart(m2["n_hub"])}')
    lines.append(f'        연관 목록 등장 비율  대상 {pct(len(m2["t_freq"]), m2["t_n"])} vs 비대상 {pct(len(m2["n_freq"]), m2["n_n"])}'
                 f' │ 빈도(등장한 곳만)  대상 {quart(m2["t_freq"])} / 비대상 {quart(m2["n_freq"])}')

    # ── 측정 3 ─────────────────────────────────────────────────────────
    quiet = {pid: {} for pid in all_linked}
    lost_cells = 0
    for d in dates:
        for pid, (s, value) in diagnose(slug, d, all_linked).items():
            if value is not None: quiet[pid][d] = value
            elif s == 'timeout': lost_cells += 1
    near = {o: [(c, km(catalog[o]['xy'], catalog[c]['xy'])) for c in all_linked
                if c != o and compatible(catalog[o], catalog[c]) and km(catalog[o]['xy'], catalog[c]['xy']) <= MAX_KM]
            for o in all_linked}

    tallies = {k: new_tally() for k in TALLIES}
    slots = {'crowded': 0, 'eligible': 0, 'live_calls': 0, 'live_empty': 0, 'lost_cells': lost_cells}
    live_slots = []
    for d in dates:
        for o in all_linked:
            oq = quiet[o].get(d)
            if oq is None or oq >= CROWDED_BELOW: continue
            slots['crowded'] += 1
            nearby = [(c, dist) for c, dist in near[o] if d in quiet[c]]
            eligible = [(rec(quiet[c][d], dist), c) for c, dist in nearby if quiet[c][d] - oq >= MIN_GAIN]
            if nearby:
                for _ in range(SIMS):
                    tally(tallies['no_gain'], o, random.sample([c for c, _ in nearby], min(LIMIT, len(nearby))), rep, freq)
            if not eligible: continue
            slots['eligible'] += 1; live_slots.append((o, d))
            related_names = rel_by_base.get(key[o], set())
            related = [x for x in eligible if key[x[1]] in related_names]
            regional = [x for x in eligible if key[x[1]] not in related_names]
            for _ in range(SIMS):
                tally(tallies['algo'], o, service_draw(related, regional), rep, freq)
                tally(tallies['same_pool'], o, random.sample([c for _, c in eligible], min(LIMIT, len(eligible))), rep, freq)

    for o, d in random.sample(live_slots, min(LIVE_PER_REGION, len(live_slots))):
        try:
            data = api_get(f'/places/{o}/alternatives?date={d}&limit={LIMIT}')
        except (urllib.error.HTTPError, TimeoutError, urllib.error.URLError):
            continue
        slots['live_calls'] += 1
        picks = [(a.get('place') or {}).get('id') or a.get('placeId') for a in (data.get('alternatives') or [])]
        if not picks: slots['live_empty'] += 1
        tally(tallies['live'], o, [p for p in picks if p], rep, freq)

    lines.append('  측정3 ' + line3('(a) 서비스 뽑기 규칙', tallies['algo']))
    lines.append('        ' + line3('(b) 같은 풀 무작위', tallies['same_pool']))
    lines.append('        ' + line3('(c) 개선폭 없이 무작위', tallies['no_gain']))
    lines.append('        ' + line3('실제 대안 API 표본', tallies['live']))
    lines.append(f'        붐빔 칸 {slots["crowded"]} · 자격 후보 있는 칸 {slots["eligible"]} · 시간 초과로 빠진 (장소×날짜) {lost_cells}')
    return {'row': row, 'm2': m2, 'tallies': tallies, 'slots': slots, 'lines': lines}

today = datetime.date.today()
rows1, M2 = [], {'t_hub': [], 'n_hub': [], 't_n': 0, 'n_n': 0, 't_freq': [], 'n_freq': []}
M3 = {k: new_tally() for k in TALLIES}; SLOTS = {}
for slug, label, legal, tour, word in REGIONS:
    path = os.path.join(CACHE, f'{today.isoformat()}-{slug}.json')
    if os.path.exists(path):
        result = json.load(io.open(path, encoding='utf-8')); note = ' (앞선 실행 결과를 다시 쓴다)'
    else:
        print(f'\n[{label}] 받는 중…', flush=True)
        result = measure_region(slug, label, legal, tour, word, today); note = ''
        io.open(path, 'w', encoding='utf-8').write(json.dumps(result, ensure_ascii=False))
    print(f'\n[{label}]{note}'); print('\n'.join(result['lines']), flush=True)
    rows1.append(result['row'])
    for k in ('t_hub', 'n_hub', 't_freq', 'n_freq'): M2[k] += result['m2'][k]
    M2['t_n'] += result['m2']['t_n']; M2['n_n'] += result['m2']['n_n']
    for k in TALLIES: add(M3[k], result['tallies'][k])
    add(SLOTS, result['slots'])

print('\n' + '=' * 110)
print('[측정 1] 지역별 커버리지 — "자료 없음 안내 분류"(HS·NA·VE·LS·EX·EV) 중 집중률에 이어진 비율')
for r in rows1:
    print(f'  {r["label"]:5s} {pct(r["ann_linked"], r["ann"])}  ({r["ann_linked"]}/{r["ann"]}) · 못 이음 중 비슷한 이름 있음 {r["similar"]}/{r["unlinked"]}'
          f' · 쇼핑 {r["sh_linked"]}/{r["sh"]} · 카탈로그 {r["catalog"]} · 집중률 응답 {r["cn"]} · 중심 목록 {r["hub"]}→이어짐 {r["reps"]}')
T = {}
for r in rows1: add(T, {k: v for k, v in r.items() if isinstance(v, int)})
print(f'  합계  {pct(T["ann_linked"], T["ann"])}  ({T["ann_linked"]}/{T["ann"]}) · 지역 평균 {st.mean(100 * r["ann_linked"] / r["ann"] for r in rows1 if r["ann"]):.1f}%'
      f' · 못 이음 중 비슷한 이름 있음 {T["similar"]}/{T["unlinked"]} · 서버가 모르는 id {T["missing"]} · 시간 초과 {T["timeout"]}')

print('\n[측정 2] 합계')
print(f'  대표 관광지로 이어진 비율  대상 {pct(len(M2["t_hub"]), M2["t_n"])} vs 비대상 {pct(len(M2["n_hub"]), M2["n_n"])}'
      f' │ 순서  대상 {quart(M2["t_hub"])} / 비대상 {quart(M2["n_hub"])}')
print(f'  연관 목록 등장 비율  대상 {pct(len(M2["t_freq"]), M2["t_n"])} vs 비대상 {pct(len(M2["n_freq"]), M2["n_n"])}'
      f' │ 빈도  대상 {quart(M2["t_freq"])} / 비대상 {quart(M2["n_freq"])}')

print(f'\n[측정 3] 합계 — 붐빔 칸 {SLOTS["crowded"]} · 자격 후보가 있는 칸 {SLOTS["eligible"]}'
      f' · 실제 API 표본 {SLOTS["live_calls"]}회 (빈 목록 {SLOTS["live_empty"]}) · 시간 초과로 빠진 칸 {SLOTS["lost_cells"]}')
for name, k in (('(a) 서비스 뽑기 규칙', 'algo'), ('(b) 같은 풀 무작위', 'same_pool'),
                ('(c) 개선폭 없이 무작위', 'no_gain'), ('실제 대안 API 표본', 'live')):
    print('  ' + line3(name, M3[k]))
