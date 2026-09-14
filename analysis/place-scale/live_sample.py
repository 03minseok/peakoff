# -*- coding: utf-8 -*-
"""실제 대안 API가 같은 붐빔 칸에서 무작위보다 유명한 곳을 고르는가 — coverage.py 측정 3의 표본 보강.

coverage.py의 측정 3은 서비스 뽑기를 파이썬으로 흉내 냈고, 실제 API 표본은 80회뿐이었다.
그런데 실제 표본의 역방향(69.8%)이 흉내(45.2%)보다 높았다. 흉내가 연관 관광지 여부를
거친 이름 매칭으로 가려 연관 자리 보장(연관 후보는 더 유명하다)을 덜 반영했을 수 있다.

그래서 **같은 붐빔 칸**에서 세 가지를 맞댄다.
  실제   대안 API가 돌려준 3곳 (근거 문구로 연관/지역 출처를 가른다)
  흉내   coverage.py와 같은 뽑기 흉내 (칸마다 40번)
  무작위 같은 자격 후보 풀에서 균등 3곳 (칸마다 40번)

역방향 두 가지
  중심 순서  서비스가 이은 대표 관광지 순서로 후보가 원래 장소보다 앞 (둘 다 순서가 있는 쌍만)
  연관 빈도  연관 목록(관광지 유형) 등장 빈도가 후보 > 원래 장소 (모든 쌍, 같음은 따로 센다)

⚠️ 검증용이다. 서비스는 이 파일을 읽지 않고, 이 파일은 서비스 코드를 바꾸지 않는다.
실행: 백엔드를 실데이터 모드로 띄운 뒤  python analysis/place-scale/live_sample.py
"""
import datetime, io, json, math, os, random, re, sys, time, urllib.error, urllib.parse, urllib.request

sys.stdout.reconfigure(encoding='utf-8')
random.seed(20260915)
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
KEY = re.search(r'service-key:\s*"([^"]+)"',
    io.open(os.path.join(ROOT, 'backend/src/main/resources/application-local.yml'), encoding='utf-8').read()).group(1)
KTO = 'https://apis.data.go.kr/B551011'
COMMON = f'?serviceKey={KEY}&MobileOS=ETC&MobileApp=PEAKOFF&_type=json'
API = os.environ.get('PEAKOFF_API', 'http://localhost:8080/api')

REGIONS = [
    ('gyeongju', '경주', '4713000000', '4713000000', '경주'),
    ('jeju', '제주시', '5011000000', '5011000000', '제주'),
    ('seogwipo', '서귀포', '5013000000', '5013000000', '서귀포'),
    ('sokcho', '속초', '5121000000', '5121000000', '속초'),
    ('taean', '태안', '4482500000', '4482500000', '태안'),
    ('chuncheon', '춘천', '5111000000', '5111000000', '춘천'),
    ('gapyeong', '가평', '4182000000', '4182000000', '가평'),
    ('chungju', '충주', '4313000000', '4313000000', '충주'),
    ('tongyeong', '통영', '4822000000', '4822000000', '통영'),
    ('namwon', '남원', '5219000000', '5219000000', '남원'),
]   # 여수는 오늘 집중률 응답이 비어 붐빔 칸이 없다 (coverage.py 측정 1)

SLOTS_PER_REGION = 50; SIMS = 40; LIMIT = 3; POOL = 3; BIAS = 1.2
MIN_GAIN = 5; MAX_KM = 15.0; PENALTY_PER_KM = 5.0; W_Q = 0.7; W_P = 0.3; CROWDED_BELOW = 35
RELATED_NOTE = '함께 찾은 곳'   # CandidateSource.RELATED 문구의 조각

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

def diagnose(slug, date, ids):
    out = {}
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        data = api_post('/courses/diagnose', {'region': slug, 'startDate': date, 'nights': 0,
                        'slots': [{'day': 1, 'order': j + 1, 'placeId': p} for j, p in enumerate(chunk)]})
        for s in data['slots']:
            linked = s.get('quietness') is not None or s.get('gap') == 'DATE_OUT_OF_FORECAST'
            out[s['place']['id']] = (linked, s.get('quietness'))
    return out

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

def weighted_pick(pool):
    top = sorted(pool, key=lambda x: -x[0])[:POOL]
    weights = [max(score, 1) ** BIAS for score, _ in top]
    roll = random.random() * sum(weights)
    for (score, c), w in zip(top, weights):
        roll -= w
        if roll <= 0: return (score, c)
    return top[-1]

def service_draw(related, regional):
    drawn = []
    for pool in (related, regional):
        if pool and len(drawn) < LIMIT: drawn.append(weighted_pick(pool))
    rest = [x for x in related + regional if x not in drawn]
    while len(drawn) < LIMIT and rest:
        picked = weighted_pick(rest); drawn.append(picked); rest.remove(picked)
    return [c for _, c in drawn]

def new_tally(): return {'picks': 0, 'hub_known': 0, 'hub_rev': 0, 'freq_rev': 0, 'freq_tie': 0, 'related': 0}

def tally(t, o, picks, rep, freq, related_ids=()):
    for c in picks:
        t['picks'] += 1; t['related'] += c in related_ids
        t['freq_rev'] += freq(c) > freq(o); t['freq_tie'] += freq(c) == freq(o)
        if o in rep and c in rep:
            t['hub_known'] += 1; t['hub_rev'] += rep[c] < rep[o]

def add(total, part):
    for k, v in part.items(): total[k] = total.get(k, 0) + v

def line(name, t):
    return (f'{name:14s} 뽑힌 쌍 {t["picks"]:6d} · 연관 출처 {pct(t["related"], t["picks"])}'
            f' │ 중심 순서 아는 쌍 {t["hub_known"]:5d} → 역방향 {pct(t["hub_rev"], t["hub_known"])}'
            f' │ 연관 빈도 역방향 {pct(t["freq_rev"], t["picks"])} (같음 {pct(t["freq_tie"], t["picks"])})')

today = datetime.date.today()
def next_weekday(start, weekday):
    return start + datetime.timedelta(days=(weekday - start.weekday()) % 7 or 7)
first_wed, first_sat = next_weekday(today, 2), next_weekday(today, 5)
DATES = sorted(d.isoformat() for d in (first_wed, first_sat, first_wed + datetime.timedelta(7), first_sat + datetime.timedelta(7)))

KINDS = ('live', 'live_related', 'live_regional', 'sim', 'random')
TOTAL = {k: new_tally() for k in KINDS}; COUNTS = {}
print(f'날짜 {DATES}', flush=True)
for slug, label, legal, tour, word in REGIONS:
    area, signgu, regn, lsig = legal[:2], legal[:5], tour[:2], tour[2:5]
    catalog = {}
    for it in kto('KorService2/areaBasedList2', f'&numOfRows=5000&pageNo=1&arrange=A&lDongRegnCd={regn}&lDongSignguCd={lsig}'):
        cid, title = str(it.get('contentid', '')).strip(), (it.get('title') or '').strip()
        try: x, y = float(it.get('mapx')), float(it.get('mapy'))
        except (TypeError, ValueError): continue
        c1 = (it.get('lclsSystm1') or '').strip()
        if not cid or not title or not c1 or not (33.0 <= y <= 38.7 and 124.5 <= x <= 132.0): continue
        catalog[cid] = {'name': title, 'xy': (y, x), 'c1': c1, 'c2': (it.get('lclsSystm2') or '').strip()}
    rel_by_base, freq_sets = {}, {}
    for it in kto('TarRlteTarService1/areaBasedList1', f'&numOfRows=20000&pageNo=1&baseYm=202504&areaCd={area}&signguCd={signgu}'):
        if str(it.get('rlteSignguCd', '')).strip() != signgu: continue
        b, r = norm(it['tAtsNm'], word), norm(it['rlteTatsNm'], word)
        rel_by_base.setdefault(b, set()).add(r)
        if it.get('rlteCtgryLclsNm') == '관광지': freq_sets.setdefault(r, set()).add(b)
    rep = {p['id']: i + 1 for i, p in enumerate(api_get(f'/places?region={slug}&limit=100'))}
    key = {pid: norm(p['name'], word) for pid, p in catalog.items()}
    freq = lambda pid: len(freq_sets.get(key.get(pid), ()))

    linked = [pid for pid, (ok, _) in diagnose(slug, DATES[0], list(catalog)).items() if ok]
    quiet = {d: {pid: q for pid, (_, q) in diagnose(slug, d, linked).items() if q is not None} for d in DATES}

    slots = []
    for d in DATES:
        for o, oq in quiet[d].items():
            if oq >= CROWDED_BELOW: continue
            eligible = [(rec(quiet[d][c], km(catalog[o]['xy'], catalog[c]['xy'])), c) for c in quiet[d]
                        if c != o and compatible(catalog[o], catalog[c])
                        and km(catalog[o]['xy'], catalog[c]['xy']) <= MAX_KM and quiet[d][c] - oq >= MIN_GAIN]
            if eligible: slots.append((o, d, eligible))

    region = {k: new_tally() for k in KINDS}; counts = {'slots': 0, 'calls': 0, 'outside_pool': 0, 'live_picks': 0}
    for o, d, eligible in random.sample(slots, min(SLOTS_PER_REGION, len(slots))):
        try:
            data = api_get(f'/places/{urllib.parse.quote(o)}/alternatives?date={d}&limit={LIMIT}')
        except (urllib.error.HTTPError, TimeoutError, urllib.error.URLError):
            continue
        counts['slots'] += 1; counts['calls'] += 1
        alts = data.get('alternatives') or []
        live = [((a.get('place') or {}).get('id'), RELATED_NOTE in (a.get('reason') or '')) for a in alts]
        live = [(pid, is_rel) for pid, is_rel in live if pid]
        pool_ids = {c for _, c in eligible}
        counts['live_picks'] += len(live); counts['outside_pool'] += sum(pid not in pool_ids for pid, _ in live)
        live_related = {pid for pid, is_rel in live if is_rel}
        tally(region['live'], o, [pid for pid, _ in live], rep, freq, live_related)
        tally(region['live_related'], o, [pid for pid, is_rel in live if is_rel], rep, freq, live_related)
        tally(region['live_regional'], o, [pid for pid, is_rel in live if not is_rel], rep, freq, live_related)

        crude_related = rel_by_base.get(key[o], set())
        related = [x for x in eligible if key[x[1]] in crude_related]
        regional = [x for x in eligible if key[x[1]] not in crude_related]
        related_ids = {c for _, c in related}
        for _ in range(SIMS):
            tally(region['sim'], o, service_draw(related, regional), rep, freq, related_ids)
            tally(region['random'], o, random.sample([c for _, c in eligible], min(LIMIT, len(eligible))), rep, freq, related_ids)

    print(f'\n[{label}] 붐빔 칸 표본 {counts["slots"]} (전체 {len(slots)}) · 실제 뽑힌 곳 {counts["live_picks"]} · 흉내 풀 밖 {counts["outside_pool"]}')
    for name, k in (('실제', 'live'), ('  └ 연관 출처', 'live_related'), ('  └ 지역 출처', 'live_regional'),
                    ('흉내', 'sim'), ('같은 풀 무작위', 'random')):
        print('  ' + line(name, region[k]))
    sys.stdout.flush()
    for k in KINDS: add(TOTAL[k], region[k])
    add(COUNTS, counts)

print('\n' + '=' * 110)
print(f'[합계] 붐빔 칸 표본 {COUNTS["slots"]} · 실제 뽑힌 곳 {COUNTS["live_picks"]} · 흉내 풀 밖 {COUNTS["outside_pool"]}')
for name, k in (('실제', 'live'), ('  └ 연관 출처', 'live_related'), ('  └ 지역 출처', 'live_regional'),
                ('흉내', 'sim'), ('같은 풀 무작위', 'random')):
    print('  ' + line(name, TOTAL[k]))
