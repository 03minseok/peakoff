# -*- coding: utf-8 -*-
"""PLACE OFF B2 규모 역전 방지 관문 — A(지금) vs B2(소형→대형만 차단), 지역마다 같은 칸에서 맞댄다.

B2 규칙
  규모 등급  같은 시군구 안 최근 12개월 검색량 순위 — 상위 20% = 3 · 중간 40% = 2 · 하위 40% = 1 · 검색량 없음·매칭 실패 = 0
             동률은 같은 등급(경계 위치의 값 이상이면 위 등급). 그래서 실제 비율이 20·40·40에서 조금 어긋날 수 있다.
  관문       원래 장소 등급 = 1 AND 후보 등급 = 3 일 때만 후보 제외. 그 밖(미상 포함)은 통과 — 미상은 "소형"이 아니라 "판단 보류"다.
  점수       검색량은 점수에 넣지 않는다. 70:30 · +5 · 15km · 분류 · Pool 3 · WeightedPicker 1.2 · 재정렬 없음 그대로.
  순서       후보 수집 → 자기 자신·중복 → 분류 → 15km → 그날 집중률 → +5 → [B2] → 70:30 → 출처별 한 자리 보장 → 뽑기.
             차단된 후보를 부족하다고 되살리지 않는다. 새 fallback은 없다(서비스의 지역 카탈로그 경로는 원래 있는 공식 경로다).

재현성
  실행마다 analysis/place-scale/b2-runs/<실행시각>/ 에 결과를 쓴다. 기존 폴더는 덮어쓰지 않는다.
  공사 응답 · 서버 진단 결과를 snapshots/ 에 남긴다(인증키·요청 URL 없음).
  --snapshot <이전 실행 폴더> 로 같은 스냅샷을 다시 쓰면 공사·서버를 부르지 않고 같은 seed로 같은 결과가 나온다.

⚠️ 검색건수는 방문 수가 아니다. 데이터랩 CSV는 실험 자료다 — 서비스는 이 파일도 CSV도 읽지 않는다.
⚠️ 이름 매칭·정규화는 서비스의 PlaceNameMatcher 그대로다 (SearchRankMatch · NameLink · NameKeys).
⚠️ 코스 중복 제외(exclude)는 재현하지 않는다 — 오프라인 실험에는 사용자가 짠 코스가 없다.
⚠️ 혼잡 경계는 서비스 코드(CongestionLevel) 그대로다 — 한적도 < 35 붐빔 · ≥ 65 한적.

실행: 백엔드를 실데이터 모드로 띄운 채
      python analysis/place-scale/search_rank_b2.py seogwipo gyeongju ...     (생략하면 11개 지역 전부)
      python analysis/place-scale/search_rank_b2.py seogwipo --snapshot analysis/place-scale/b2-runs/<실행시각>
"""
import argparse, csv, datetime, glob, hashlib, io, json, math, os, platform, random, re, statistics as st, subprocess, sys, tempfile, time, urllib.error, urllib.request
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
CLASSES = os.path.join(ROOT, 'backend/build/classes/java/main')
API = os.environ.get('PEAKOFF_API', 'http://localhost:8080/api')
WORK = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank'); os.makedirs(WORK, exist_ok=True)
KTO = 'https://apis.data.go.kr/B551011'

# SupportedRegion 그대로: 슬러그 → (데이터랩 시군구 이름, 법정동, 관광정보 법정동, 지역 이름)
REGIONS = {
    'gyeongju': ('경주시', '4713000000', '4713000000', '경상북도 경주시'),
    'jeju': ('제주시', '5011000000', '5011000000', '제주특별자치도 제주시'),
    'seogwipo': ('서귀포시', '5013000000', '5013000000', '제주특별자치도 서귀포시'),
    'yeosu': ('여수시', '4613000000', '1213000000', '전라남도 여수시'),
    'sokcho': ('속초시', '5121000000', '5121000000', '강원특별자치도 속초시'),
    'taean': ('태안군', '4482500000', '4482500000', '충청남도 태안군'),
    'chuncheon': ('춘천시', '5111000000', '5111000000', '강원특별자치도 춘천시'),
    'gapyeong': ('가평군', '4182000000', '4182000000', '경기도 가평군'),
    'chungju': ('충주시', '4313000000', '4313000000', '충청북도 충주시'),
    'tongyeong': ('통영시', '4822000000', '4822000000', '경상남도 통영시'),
    'namwon': ('남원시', '5219000000', '5219000000', '전북특별자치도 남원시'),
}
ANNOUNCE = {'HS', 'NA', 'VE', 'LS', 'EX', 'EV'}
MIN_GAIN = 5; MAX_KM = 15.0; PENALTY_PER_KM = 5.0; W_Q = 70; W_P = 30      # AlternativeStandard · RecommendationScorer · ScoreWeights.DEFAULT
CROWDED_BELOW = 35; POOL = 3; BIAS = 1.2; LIMIT = 3                        # CongestionLevel · WeightedPicker · AlternativeSheet
TOP, MID = 0.20, 0.60
SEED = 20260914
# 사전 설정한 판단 기준 (바꾸지 않는다)
CRIT_FULL3_DROP_PP = 1.5; CRIT_DISTINCT_DROP_PCT = 5.0; CRIT_FIXED_RISE_PP = 2.0

MID_TO_C1 = {'자연관광': {'NA'}, '문화관광': {'VE', 'EX'}, '역사관광': {'HS', 'VE'}, '체험관광': {'EX'},
             '레저스포츠': {'LS', 'EX'}, '쇼핑': {'SH'}, '음식': {'FD'}, '숙박': {'AC'}}      # 기타관광은 전부 허용
SMALL_TO_C2 = {'자연경관(산)': {'NA01'}, '자연관광(산)': {'NA01'}, '자연경관(하천/해양)': {'NA02'}, '자연생태': {'NA03'}, '자연공원': {'NA04'}}
# 검색 행이 장소 이름을 품고, 덧붙은 부분이 부속 시설이면 그 행의 검색량을 본체 규모로 쓰지 않는다 (2026-09-14).
# "태안해안국립공원기지포탐방지원센터(343)"가 국립공원을 소형으로 만들어, 그 자리에서 만리포·천리포를 잘못 막았다.
SUB_FACILITY = re.compile(r'안내소|안내센터|지원센터|매표소|제\d+센터|수영장|물놀이장|방파제|스튜디오|워터파크|탐방로|등산로|선착장|주차장|휴게소')

# ── 도구 ───────────────────────────────────────────────────────────────
def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''): h.update(chunk)
    return h.hexdigest()

def with_retry(fn, attempts=3):
    for i in range(attempts):
        try: return fn()
        except urllib.error.HTTPError: raise
        except (TimeoutError, urllib.error.URLError, ConnectionError):
            if i == attempts - 1: raise
            time.sleep(5 * (i + 1))

_KEY = None
def kto(path, q):
    global _KEY
    if _KEY is None:
        _KEY = re.search(r'service-key:\s*"([^"]+)"', io.open(os.path.join(ROOT, 'backend/src/main/resources/application-local.yml'), encoding='utf-8').read()).group(1)
    url = f'{KTO}/{path}?serviceKey={_KEY}&MobileOS=ETC&MobileApp=PEAKOFF&_type=json{q}'
    body = with_retry(lambda: json.loads(urllib.request.urlopen(url, timeout=90).read().decode('utf-8'))['response']['body'])
    it = (body.get('items') or {}); it = it.get('item') if isinstance(it, dict) else None
    return it or []

def api_post(path, payload):
    def send():
        req = urllib.request.Request(API + path, data=json.dumps(payload).encode('utf-8'), headers={'Content-Type': 'application/json'}, method='POST')
        return json.loads(urllib.request.urlopen(req, timeout=180).read().decode('utf-8'))['data']
    return with_retry(send)

def diagnose(slug, date, ids):
    out = {}
    def chunk(part):
        try:
            data = api_post('/courses/diagnose', {'region': slug, 'startDate': date, 'nights': 0,
                            'slots': [{'day': 1, 'order': i + 1, 'placeId': p} for i, p in enumerate(part)]})
        except urllib.error.HTTPError:
            if len(part) > 1: chunk(part[:len(part) // 2]); chunk(part[len(part) // 2:])
            return
        for s in data['slots']:
            gap = s.get('gap'); pid = s['place']['id']
            if s.get('quietness') is not None or gap == 'DATE_OUT_OF_FORECAST': out[pid] = ('linked', s.get('quietness'))
            elif gap == 'PLACE_NOT_FORECASTED': out[pid] = ('not_linked', None)
            else: out[pid] = ('not_target', None)
    for i in range(0, len(ids), 50): chunk(ids[i:i + 50])
    return out

def java(main, *args):
    subprocess.run(['java', '-Dfile.encoding=UTF-8', '-cp', CLASSES, os.path.join(HERE, main), *args], check=True)
def write_lines(path, lines): io.open(path, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
def read_tsv(path): return [line.rstrip('\n').split('\t') for line in io.open(path, encoding='utf-8') if line.strip()]
def write_csv(path, header, rows):
    with io.open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)

def km(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0]); dl = math.radians(b[1] - a[1])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))
def half_up(x): return int(math.floor(x + 0.5))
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

def ratio(n, d): return n / d if d else None
def pct(v, digits=1): return '-' if v is None else f'{100 * v:.{digits}f}%'

def grade_by_value(values):
    if not values: return {}, {'n': 0}
    vs = sorted(values.values(), reverse=True); n = len(vs)
    top_cut, mid_cut = vs[math.ceil(TOP * n) - 1], vs[math.ceil(MID * n) - 1]
    grades = {p: 3 if v >= top_cut else 2 if v >= mid_cut else 1 for p, v in values.items()}
    return grades, {'n': n, 'top_cut': top_cut, 'mid_cut': mid_cut, 'tie_at_top': vs.count(top_cut), 'tie_at_mid': vs.count(mid_cut),
                    'share_3': sum(g == 3 for g in grades.values()) / n, 'share_2': sum(g == 2 for g in grades.values()) / n,
                    'share_1': sum(g == 1 for g in grades.values()) / n}

def parse_catalog(items):                                                          # KtoPlaceClient.toPlace
    catalog = {}
    for it in items:
        cid, title = str(it.get('contentid', '')).strip(), (it.get('title') or '').strip()
        try: x, y = float(it.get('mapx')), float(it.get('mapy'))
        except (TypeError, ValueError): continue
        c1 = (it.get('lclsSystm1') or '').strip()
        if not cid or not title or not c1 or not (33.0 <= y <= 38.7 and 124.5 <= x <= 132.0): continue
        catalog[cid] = {'name': title, 'xy': (y, x), 'c1': c1, 'c2': (it.get('lclsSystm2') or '').strip()}
    return catalog

def find_csv(label):
    found = []
    for path in glob.glob(os.path.expanduser(f'~/Downloads/*_{label}_*데이터랩*/*지역별 관광지 검색순위.csv')):
        with io.open(path, encoding='utf-8-sig') as f: rows = list(csv.DictReader(f))
        if len({r['중분류 카테고리'] for r in rows}) >= 3:                           # 한 분류만 받은 파일은 쓰지 않는다
            m = re.search(r'_(\d{6})-(\d{6})_', os.path.basename(os.path.dirname(path)))
            found.append({'file': os.path.basename(path), 'folder': os.path.basename(os.path.dirname(path)), 'path': path, 'rows': rows,
                          'period': f'{m.group(1)}-{m.group(2)}' if m else '', 'sha256': sha256(path)})
    return max(found, key=lambda x: x['folder']) if found else None

# ── 원자료 (공사 · 서버) — 스냅샷 ────────────────────────────────────────
def load_or_fetch(slug, snap_in, snap_dir, today):
    label, legal, tour, _ = REGIONS[slug]
    area, signgu, regn, lsig = legal[:2], legal[:5], tour[:2], tour[2:5]
    keys = ('catalog_items', 'congestion_items', 'related_items', 'diagnosis')
    if snap_in:
        src = os.path.join(snap_in, 'snapshots', slug)
        S = {k: json.load(io.open(os.path.join(src, f'{k}.json'), encoding='utf-8')) for k in keys}
    else:
        S = {'catalog_items': kto('KorService2/areaBasedList2', f'&numOfRows=5000&pageNo=1&arrange=A&lDongRegnCd={regn}&lDongSignguCd={lsig}'),
             'congestion_items': kto('TatsCnctrRateService/tatsCnctrRatedList', f'&numOfRows=10000&pageNo=1&areaCd={area}&signguCd={signgu}'),
             'related_items': kto('TarRlteTarService1/areaBasedList1', f'&numOfRows=20000&pageNo=1&baseYm=202504&areaCd={area}&signguCd={signgu}')}
        dates = sorted({f'{d[:4]}-{d[4:6]}-{d[6:8]}' for d in (str(it.get('baseYmd', '')).strip() for it in S['congestion_items'])
                        if len(d) == 8 and d >= today.strftime('%Y%m%d')})
        cache = os.path.join(WORK, f'{slug}-quiet-{today.isoformat()}.json')
        cached = json.load(io.open(cache, encoding='utf-8')) if os.path.exists(cache) else None
        if cached and cached.get('dates') == dates:
            S['diagnosis'] = {'dates': dates, 'probe': cached['probe'], 'status': cached['status'], 'quiet': cached['quiet'], 'source': f'같은 날 서버 진단 캐시 ({today})'}
        else:
            catalog = parse_catalog(S['catalog_items'])
            probe = dates[1] if len(dates) > 1 else (today + datetime.timedelta(days=1)).isoformat()
            status = {pid: s for pid, (s, _) in diagnose(slug, probe, list(catalog)).items()}
            linked = [p for p in catalog if status.get(p) == 'linked']
            quiet = defaultdict(dict)
            for d in dates:
                for pid, (s, v) in diagnose(slug, d, linked).items():
                    if v is not None: quiet[pid][d] = v
            S['diagnosis'] = {'dates': dates, 'probe': probe, 'status': status, 'quiet': quiet, 'source': f'서버 진단 API ({datetime.datetime.now().isoformat(timespec="seconds")})'}
    out = os.path.join(snap_dir, slug); os.makedirs(out, exist_ok=True)
    hashes = {}
    for k in keys:
        p = os.path.join(out, f'{k}.json')
        json.dump(S[k], io.open(p, 'w', encoding='utf-8'), ensure_ascii=False)
        hashes[k] = sha256(p)
    return S, hashes

# ── 지역 하나 ───────────────────────────────────────────────────────────
def analyze(slug, S, found, run_dir, sims):
    label, legal, tour, rname = REGIONS[slug]
    region_args = (legal, tour, rname)
    tmp = lambda k: os.path.join(WORK, f'b2-{slug}-{k}')
    catalog = parse_catalog(S['catalog_items'])
    by_name, name_count = {}, Counter()
    for pid, p in catalog.items(): by_name.setdefault(p['name'], pid); name_count[p['name']] += 1
    D = S['diagnosis']; dates, status = D['dates'], D['status']; quiet = defaultdict(dict, D['quiet'])
    linked = [p for p in catalog if status.get(p) == 'linked']
    targets = [p for p in linked if catalog[p]['c1'] in ANNOUNCE]
    signgu = legal[:5]
    print(f'\n{"#" * 90}\n# {label}  카탈로그 {len(catalog)} · 집중률에 이어진 장소 {len(linked)} (예측 대상 분류 {len(targets)}) · 예측 창 {dates[0] if dates else "-"}~{dates[-1] if dates else "-"} ({len(dates)}일)', flush=True)

    # 연관 관광지 — 서비스 경로 그대로
    grouped = defaultdict(list)
    for it in S['related_items']:
        o, r = (it.get('tAtsNm') or '').strip(), (it.get('rlteTatsNm') or '').strip()
        if o and r and str(it.get('rlteSignguCd', '')).strip() == signgu: grouped[o].append(it)
    def rank_of(it):
        try: return int(it.get('rlteRank'))
        except (TypeError, ValueError): return 10 ** 9
    related_by = {o: list(dict.fromkeys(it['rlteTatsNm'].strip() for it in sorted(rows, key=rank_of))) for o, rows in grouped.items()}
    all_rel = sorted({n for names in related_by.values() for n in names})
    write_lines(tmp('cat.txt'), list(by_name)); write_lines(tmp('rel.txt'), all_rel or ['-'])
    java('NameLink.java', tmp('cat.txt'), tmp('rel.txt'), tmp('rel-out.tsv'), *region_args)
    resolve = {q: h for q, h in read_tsv(tmp('rel-out.tsv'))}
    write_lines(tmp('origins.txt'), list(related_by) or ['-']); write_lines(tmp('linked-names.txt'), sorted({catalog[p]['name'] for p in linked}) or ['-'])
    java('NameLink.java', tmp('origins.txt'), tmp('linked-names.txt'), tmp('origin-out.tsv'), *region_args)
    origin_link = {q: h for q, h in read_tsv(tmp('origin-out.tsv')) if h and h != '-'}

    # 검색순위 — 이름 연결 감사
    ranks, row_state, place_state, reverse_singles = [], {}, {}, {}
    search_before, search_after, chosen = {}, {}, {}
    sgg_mismatch = 0
    if found:
        ranks = [{'row': i, 'rank': int(r['순위']), 'name': r['관광지명'].strip(), 'count': int(r['검색건수']),
                  'mid': r['중분류 카테고리'], 'small': r['소분류 카테고리'], 'sgg': r['시/군/구'].strip()} for i, r in enumerate(found['rows'])]
        sgg_mismatch = sum(r['sgg'] != label for r in ranks)
        io.open(tmp('catalog.tsv'), 'w', encoding='utf-8').write(''.join(f'{pid}\t{p["name"]}\n' for pid, p in catalog.items()))
        io.open(tmp('rank.tsv'), 'w', encoding='utf-8').write(''.join(f'{r["row"]}\t{r["name"]}\n' for r in ranks))
        java('SearchRankMatch.java', tmp('catalog.tsv'), tmp('rank.tsv'), tmp('forward.tsv'), tmp('reverse.tsv'), *region_args)
        forward = {int(row): (hit, [s for s in singles.split('|') if s]) for row, hit, singles in read_tsv(tmp('forward.tsv'))}
        reverse_singles = {pid: [s for s in singles.split('|') if s] for pid, hit, singles in read_tsv(tmp('reverse.tsv'))}
        write_lines(tmp('keys-in.txt'), sorted({r['name'] for r in ranks} | {p['name'] for p in catalog.values()}))
        java('NameKeys.java', *region_args, tmp('keys-in.txt'), tmp('keys-out.tsv'))
        norm = defaultdict(str, {n: k for n, k in read_tsv(tmp('keys-out.tsv'))})

        before_rows = defaultdict(list)                                           # 연결 전: 서비스 매처 그대로 + 여러 행이면 최댓값
        for r in ranks:
            if r['sgg'] == label and forward[r['row']][0]: before_rows[by_name[forward[r['row']][0]]].append(r)
        search_before = {p: max(x['count'] for x in rows) for p, rows in before_rows.items() if p in linked}

        def cat_ok(r, p): return r['mid'] == '기타관광' or catalog[p]['c1'] in MID_TO_C1.get(r['mid'], set())
        def sub_facility(r, p):
            """검색 행이 장소의 부속 시설(안내소·매표소·수영장·방파제·…점)인가 — 서비스 정규화 이름으로 본다."""
            rn, pn = norm[r['name']], norm[catalog[p]['name']]
            if not pn or rn == pn or pn not in rn: return False
            extra = rn.replace(pn, '', 1)
            return bool(SUB_FACILITY.search(extra)) or extra.endswith('점')
        for r in ranks:
            hit, singles = forward[r['row']]
            if r['sgg'] != label:
                row_state[r['row']] = ('AUDIT_REGION_MISMATCH', None, False, []); continue
            if hit:
                pid = by_name[hit]; exact = norm[r['name']] == norm[catalog[pid]['name']]
                if exact: state = 'CONFIRMED_SERVICE_EXACT'
                elif sub_facility(r, pid): state = 'AUDIT_SUB_FACILITY'
                elif cat_ok(r, pid): state = 'CONFIRMED_SERVICE_CONTAINS'
                else: state = 'AUDIT_CATEGORY_MISMATCH'
                row_state[r['row']] = (state, pid, exact, [])
                continue
            pool = list(dict.fromkeys(by_name[s] for s in singles))
            narrowed = [p for p in pool if cat_ok(r, p)]
            if len(narrowed) > 1 and r['small'] in SMALL_TO_C2:
                finer = [p for p in narrowed if catalog[p]['c2'] in SMALL_TO_C2[r['small']]]
                if finer: narrowed = finer
            if len(narrowed) == 1:
                p = narrowed[0]; exact = norm[r['name']] == norm[catalog[p]['name']]
                row_state[r['row']] = ('AUDIT_SUB_FACILITY' if not exact and sub_facility(r, p) else 'CONFIRMED_CATEGORY', p, exact, pool)
            elif len(narrowed) > 1: row_state[r['row']] = ('AUDIT_AMBIGUOUS', None, False, pool)
            else: row_state[r['row']] = ('NONE', None, False, pool)
        place_rows = defaultdict(list)
        for r in ranks:
            state, pid, exact, _ = row_state[r['row']]
            if state.startswith('CONFIRMED'): place_rows[pid].append(r)
        for pid, rows in place_rows.items():
            if len(rows) == 1: place_state[pid] = ('CONFIRMED', rows[0])
            else:
                exact_rows = [r for r in rows if row_state[r['row']][2]]
                place_state[pid] = ('CONFIRMED_EXACT_AMONG_MULTI', exact_rows[0]) if len(exact_rows) == 1 else ('AUDIT_MULTI', None)
        search_after = {p: s[1]['count'] for p, s in place_state.items() if s[1] is not None and p in linked}
        chosen = {p: s[1] for p, s in place_state.items() if s[1] is not None}
        audit_rows = []
        for r in ranks:
            state, pid, exact, pool = row_state[r['row']]
            audit_rows.append([label, r['rank'], r['name'], r['sgg'], r['mid'], r['small'], r['count'], forward[r['row']][0],
                               '|'.join(catalog[p]['name'] for p in pool) if pool else '|'.join(forward[r['row']][1]), state,
                               exact if pid else '', pid or '', catalog[pid]['name'] if pid else '', catalog[pid]['c1'] if pid else '',
                               catalog[pid]['c2'] if pid else '', status.get(pid, '') if pid else '',
                               place_state.get(pid, ('',))[0] if pid else '', bool(pid and chosen.get(pid) is r and pid in linked)])
        write_csv(os.path.join(run_dir, f'link_audit_{slug}.csv'),
                  ['region', 'rank', 'search_name', 'search_sgg', 'datalab_mid', 'datalab_small', 'search_count', 'service_matcher_hit', 'single_candidates',
                   'row_status', 'normalized_exact', 'place_id', 'place_name', 'place_c1', 'place_c2', 'forecast_status', 'place_status', 'used_for_grade'], audit_rows)
    G_before, info_before = grade_by_value(search_before)
    G_after, info_after = grade_by_value(search_after)

    # 정적 후보 경로 (원래 장소마다)
    rel_static, reg_static = {}, {}
    catalog_ids = list(catalog)
    for o in linked:
        oc = catalog[o]
        comp = [c for c in catalog_ids if c != o and compatible(oc, catalog[c])]
        reach = [(c, km(oc['xy'], catalog[c]['xy'])) for c in comp]
        reg_static[o] = {'comp': comp, 'reach': [(c, d) for c, d in reach if d <= MAX_KM]}
        oname = origin_link.get(oc['name'], '')
        names = related_by.get(oname, []) if oname else []
        resolved = [by_name.get(resolve.get(n, '')) for n in names]
        uniq, taken = [], set()
        for c in resolved:
            if c is None or c == o or c in taken: continue
            taken.add(c); uniq.append(c)
        comp_r = [c for c in uniq if compatible(oc, catalog[c])]
        reach_r = [(c, km(oc['xy'], catalog[c]['xy'])) for c in comp_r]
        rel_static[o] = {'has': bool(oname), 'raw': len(names), 'resolved': len({c for c in resolved if c}), 'uniq': uniq,
                         'comp': comp_r, 'reach': [(c, d) for c, d in reach_r if d <= MAX_KM]}

    # 붐빔 요청 · 퍼널
    STAGES = ['01_crowded_requests', '02_related_response', '03_raw_candidates', '04_name_coord_linked', '05_self_dup_removed',
              '06_category', '07_distance_15km', '08_forecast_on_date', '09_gain_5']
    fun = {k: Counter() for k in ('rel_req', 'rel_sum', 'all_req', 'all_req3', 'all_sum')}
    cells = []
    for d in dates:
        for o in linked:
            oq = quiet[o].get(d)
            if oq is None or oq >= CROWDED_BELOW: continue
            R, Gs = rel_static[o], reg_static[o]
            rel_data = [(c, dd) for c, dd in R['reach'] if d in quiet[c]]
            reg_data = [(c, dd) for c, dd in Gs['reach'] if d in quiet[c]]
            rel = [(rec(quiet[c][d], dd), c, quiet[c][d], dd) for c, dd in rel_data if quiet[c][d] - oq >= MIN_GAIN]
            rel_ids = {x[1] for x in rel}
            reg = [(rec(quiet[c][d], dd), c, quiet[c][d], dd) for c, dd in reg_data if quiet[c][d] - oq >= MIN_GAIN and c not in rel_ids]
            rel_counts = [1, int(R['has']), R['raw'], R['resolved'], len(R['uniq']), len(R['comp']), len(R['reach']), len(rel_data), len(rel)]
            all_counts = [1, int(R['has']), R['raw'] + len(catalog) - 1, len(catalog), len(catalog) - 1,
                          len(set(R['comp']) | set(Gs['comp'])), len({c for c, _ in R['reach']} | {c for c, _ in Gs['reach']}),
                          len({c for c, _ in rel_data} | {c for c, _ in reg_data}), len(rel) + len(reg)]
            for s, rc, ac in zip(STAGES, rel_counts, all_counts):
                fun['rel_req'][s] += rc > 0; fun['rel_sum'][s] += rc if s != '01_crowded_requests' else 0
                fun['all_req'][s] += ac > 0; fun['all_req3'][s] += ac >= LIMIT; fun['all_sum'][s] += ac if s != '01_crowded_requests' else 0
            cells.append((o, d, oq, rel, reg))
    N = len(cells)
    print(f'  붐빔 요청 {N} · 검색순위 {"있음 " + found["folder"] if found else "없음 — B2 건너뜀"}', flush=True)

    def simulate(block):
        random.seed(SEED)
        per, expo, pairs = [], Counter(), Counter()
        fixed_all, fixed3, viol, qs, ds = [], [], 0, [], []
        for o, d, oq, rel, reg in cells:
            if block:
                rel2 = [x for x in rel if not block(o, x[1])]; reg2 = [x for x in reg if not block(o, x[1])]
                removed = [x for x in rel + reg if block(o, x[1])]
            else:
                rel2, reg2, removed = rel, reg, []
            avail = rel2 + reg2
            cell = {'n': len(avail), 'removed': removed, 'top3': tuple(x[1] for x in sorted(avail, key=lambda x: -x[0])[:LIMIT]),
                    'shown': Counter()}
            if avail:
                firsts = Counter()
                for _ in range(sims):
                    drawn = service_draw(rel2, reg2); ids = [x[1] for x in drawn]
                    if len(set(ids)) != len(ids): viol += 1
                    firsts[ids[0]] += 1
                    for s, c, qc, dd in drawn:
                        if c == o or dd > MAX_KM or not compatible(catalog[o], catalog[c]) or qc - oq < MIN_GAIN: viol += 1
                        expo[c] += 1; pairs[(o, c)] += 1; cell['shown'][c] += 1; qs.append(qc); ds.append(dd)
                rate = max(firsts.values()) / sims; fixed_all.append(rate)
                if len(rel2 or reg2) >= POOL: fixed3.append(rate)
            per.append(cell)
        return {'per': per, 'expo': expo, 'pairs': pairs, 'fixed_all': fixed_all, 'fixed3': fixed3, 'viol': viol, 'qs': qs, 'ds': ds}

    def metrics(r, ref, own, base):
        total = sum(r['expo'].values()); per = r['per']
        m = {'requests': N, 'exposures': total,
             'any_candidate_rate': ratio(sum(c['n'] > 0 for c in per), N),
             'full3_count': sum(c['n'] >= LIMIT for c in per), 'full3_rate': ratio(sum(c['n'] >= LIMIT for c in per), N),
             'distinct_places': len(r['expo']),
             'max_place_exposure_rate': ratio(max(r['expo'].values()), total) if total else None,
             'top10_exposure_share': ratio(sum(v for _, v in r['expo'].most_common(10)), total),
             'fixed_first_pool3': st.mean(r['fixed3']) if r['fixed3'] else None, 'fixed_all': st.mean(r['fixed_all']) if r['fixed_all'] else None,
             'blocked_candidates': sum(len(c['removed']) for c in per), 'requests_with_block': sum(bool(c['removed']) for c in per),
             'rule_violations': r['viol'],
             'mean_candidate_quietness': st.mean(r['qs']) if r['qs'] else None, 'mean_distance_km': st.mean(r['ds']) if r['ds'] else None}
        if ref:
            qual_total = sum(len(rel) + len(reg) for _, _, _, rel, reg in cells)
            m.update({
                'grade_match_rate_targets': ratio(sum(ref.get(p, 0) > 0 for p in targets), len(targets)),
                'origin_unknown_rate': ratio(sum(not ref.get(o) for o, *_ in cells), N),
                'candidate_unknown_rate_qualified': ratio(sum(not ref.get(x[1]) for _, _, _, rel, reg in cells for x in rel + reg), qual_total),
                'candidate_unknown_rate_exposures': ratio(sum(v for (o, c), v in r['pairs'].items() if not ref.get(c)), total),
                'small_origin_requests': sum(ref.get(o) == 1 for o, *_ in cells),
                's2l_exposures': sum(v for (o, c), v in r['pairs'].items() if ref.get(o) == 1 and ref.get(c) == 3),
                's2l_requests': sum(any(ref.get(cells[i][0]) == 1 and ref.get(c) == 3 for c in per[i]['shown']) for i in range(N))})
            m['s2l_exposure_rate'] = ratio(m['s2l_exposures'], total)
            m['s2l_small_origin_request_rate'] = ratio(m['s2l_requests'], m['small_origin_requests'])
            m['unknown_bypass_exposure_rate'] = ratio(sum(v for (o, c), v in r['pairs'].items() if (not ref.get(o) and ref.get(c) == 3) or (ref.get(o) == 1 and not ref.get(c))), total)
        if own is not None and own is not ref:
            m['s2l_exposures_own_grade'] = sum(v for (o, c), v in r['pairs'].items() if own.get(o) == 1 and own.get(c) == 3)
            m['grade_match_rate_targets_own'] = ratio(sum(own.get(p, 0) > 0 for p in targets), len(targets))
        if base is not None:
            m['top3_changed_count'] = sum(set(a['top3']) != set(b['top3']) for a, b in zip(base['per'], per))
            m['top3_changed_rate'] = ratio(m['top3_changed_count'], N)
            m['full3_broken_by_gate'] = sum(a['n'] >= LIMIT and b['n'] < LIMIT for a, b in zip(base['per'], per))
            m['full3_short_before_gate'] = sum(a['n'] < LIMIT for a in base['per'])
        return m

    runs = {'A': simulate(None)}
    b2 = lambda g: (lambda o, c: g.get(o, 0) == 1 and g.get(c, 0) == 3)
    if found:
        runs['B2_before_link'] = simulate(b2(G_before))
        runs['B2'] = simulate(b2(G_after))
    M = {'A': metrics(runs['A'], G_after or None, None, None)}
    if found:
        M['B2_before_link'] = metrics(runs['B2_before_link'], G_after, G_before, runs['A'])
        M['B2'] = metrics(runs['B2'], G_after, G_after, runs['A'])

    # 판단 (사전 기준 그대로)
    judge = {}
    if found and N:
        A, B = M['A'], M['B2']
        drop_pp = 100 * (A['full3_rate'] - B['full3_rate'])
        judge = {
            'c1_s2l_blocked': B['s2l_exposures'] == 0, 's2l_exposures_A': A['s2l_exposures'], 's2l_exposures_B2': B['s2l_exposures'],
            'c2_full3_drop_pp': drop_pp, 'c2_pass': drop_pp <= CRIT_FULL3_DROP_PP,
            'c2_full3_lost_requests': A['full3_count'] - B['full3_count'], 'c2_allowed_lost_requests': math.floor(CRIT_FULL3_DROP_PP / 100 * N + 1e-9),
            'c3_distinct_drop_pct': 100 * (A['distinct_places'] - B['distinct_places']) / A['distinct_places'] if A['distinct_places'] else None,
            'c4_fixed_first_pool3_rise_pp': 100 * ((B['fixed_first_pool3'] or 0) - (A['fixed_first_pool3'] or 0)),
            'c4_fixed_all_rise_pp': 100 * ((B['fixed_all'] or 0) - (A['fixed_all'] or 0)),
            'c5_rule_violations': B['rule_violations'] + A['rule_violations']}
        judge['c3_pass'] = judge['c3_distinct_drop_pct'] is not None and judge['c3_distinct_drop_pct'] <= CRIT_DISTINCT_DROP_PCT
        judge['c4_pass'] = judge['c4_fixed_first_pool3_rise_pp'] <= CRIT_FIXED_RISE_PP and judge['c4_fixed_all_rise_pp'] <= CRIT_FIXED_RISE_PP
        judge['c5_pass'] = judge['c5_rule_violations'] == 0

    # ── 산출물 ─────────────────────────────────────────────────────────
    keys = list(M['B2'].keys()) if 'B2' in M else list(M['A'].keys())
    write_csv(os.path.join(run_dir, f'compare_{slug}.csv'), ['region', 'plan'] + keys, [[label, name] + [M[name].get(k, '') for k in keys] for name in M])
    funnel_rows = [[label, s, fun['rel_req'][s], fun['rel_sum'][s], fun['all_req'][s], fun['all_req3'][s], fun['all_sum'][s]] for s in STAGES]
    if 'B2' in M:
        funnel_rows += [[label, '10_full3_before_B2', '', '', '', M['A']['full3_count'], ''],
                        [label, '11_full3_after_B2', '', '', '', M['B2']['full3_count'], ''],
                        [label, '12_full3_broken_by_B2', '', '', '', M['B2']['full3_broken_by_gate'], ''],
                        [label, '13_short_before_B2', '', '', '', M['B2']['full3_short_before_gate'], '']]
    write_csv(os.path.join(run_dir, f'funnel_{slug}.csv'),
              ['region', 'stage', 'related_path_requests_ge1', 'related_path_candidates_sum', 'both_sources_requests_ge1', 'both_sources_requests_ge3', 'both_sources_candidates_sum'],
              funnel_rows)
    write_csv(os.path.join(run_dir, f'exposure_{slug}.csv'),
              ['region', 'place_id', 'place_name', 'c1', 'c2', 'search_count', 'scale_grade'] + [f'exposures_{n}' for n in runs],
              [[label, p, catalog[p]['name'], catalog[p]['c1'], catalog[p]['c2'], search_after.get(p, ''), G_after.get(p, 0)] + [runs[n]['expo'][p] for n in runs]
               for p in sorted(set().union(*[r['expo'] for r in runs.values()]), key=lambda p: (-runs['A']['expo'][p], p))])                         # 동률은 장소 ID 순 — 실행마다 같은 순서

    def method_of(p):
        if p in place_state:
            state, row = place_state[p]
            return f'{state}/{row_state[row["row"]][0]}' if row else state
        return 'UNMATCHED'
    n_impact = 0
    if 'B2' in M:
        rows = []
        for i, (a, b) in enumerate(zip(runs['A']['per'], runs['B2']['per'])):
            o, d, oq, rel, reg = cells[i]
            broken = a['n'] >= LIMIT and b['n'] < LIMIT
            for x in b['removed'] or ([None] if broken else []):
                s, c, qc, dd = x if x else (None, None, None, None)
                rows.append([f'{slug}|{o}|{d}', catalog[o]['name'], search_after.get(o, ''), G_after.get(o, 0),
                             catalog[c]['name'] if c else '', search_after.get(c, '') if c else '', G_after.get(c, 0) if c else '',
                             round(dd, 2) if c else '', f'{catalog[o]["c1"]}/{catalog[o]["c2"]}', f'{catalog[c]["c1"]}/{catalog[c]["c2"]}' if c else '',
                             100 - oq, (100 - qc) if c else '', oq, qc if c else '', (qc - oq) if c else '', s if c else '',
                             a['n'], b['n'], ' | '.join(catalog[p]['name'] for p in a['top3']), ' | '.join(catalog[p]['name'] for p in b['top3']),
                             set(a['top3']) != set(b['top3']), b['n'] > 0, b['n'] >= LIMIT, broken, (c in a['shown']) if c else '',
                             method_of(o), method_of(c) if c else '', (not G_after.get(o)) or (c is not None and not G_after.get(c)), '',
                             (search_after.get(c, 0) / search_after[o]) if c and search_after.get(o) else ''])
        rows.sort(key=lambda r: -(r[-1] or 0))
        write_csv(os.path.join(run_dir, f'b2_impact_{slug}.csv'),
                  ['request_id', 'origin_name', 'origin_search', 'origin_grade', 'blocked_candidate', 'candidate_search', 'candidate_grade', 'distance_km',
                   'origin_category', 'candidate_category', 'origin_concentration', 'candidate_concentration', 'origin_quietness', 'candidate_quietness',
                   'quietness_gain', 'candidate_recommendation', 'candidates_before_B2', 'candidates_after_B2', 'top3_before_B2', 'top3_after_B2',
                   'top3_changed', 'replacement_exists', 'still_full3', 'full3_broken_by_B2', 'blocked_was_shown_in_A',
                   'origin_match_method', 'candidate_match_method', 'scale_unknown_involved', 'manual_review_note', 'search_ratio_candidate_to_origin'], rows)
        n_impact = len({r[0] for r in rows})

    # 규모 미상 · 매칭 실패 (집중률에 이어진 장소 기준)
    unknown_reasons = {}
    if found:
        audit_by_place = defaultdict(list)
        for r in ranks:
            state, pid, exact, pool = row_state[r['row']]
            if pid: audit_by_place[pid].append((state, r['name']))
            elif state == 'AUDIT_AMBIGUOUS':
                for p in pool: audit_by_place[p].append((state, r['name']))
        origin_cells = Counter(o for o, *_ in cells)
        cand_appear = Counter(x[1] for _, _, _, rel, reg in cells for x in rel + reg)
        urows = []
        for p in linked:
            if G_after.get(p): continue
            states = {s for s, _ in audit_by_place.get(p, [])}
            if place_state.get(p, ('',))[0] == 'AUDIT_MULTI': reason = '다중 행 — 대표 행을 정규화 이름으로 확정 못 함'
            elif 'AUDIT_SUB_FACILITY' in states: reason = '부속 시설 행만 있음 — 안내소·매표소 등의 검색량을 본체 규모로 쓰지 않음'
            elif 'AUDIT_CATEGORY_MISMATCH' in states: reason = '카테고리 불일치로 보류'
            elif 'AUDIT_AMBIGUOUS' in states: reason = '동명·모호 — 검색 행 하나에 여러 장소 후보'
            elif 'AUDIT_REGION_MISMATCH' in states: reason = '행정구역 불일치'
            elif name_count[catalog[p]['name']] > 1: reason = '카탈로그 안 동명 장소 — 먼저 온 장소만 이어짐'
            elif reverse_singles.get(p): reason = '이름 표기 차이 — 닮은 검색 행은 있으나 서비스 매처가 확정하지 않음'
            else: reason = '검색순위 자료에 없음 — 닮은 검색 행 없음'
            urows.append([label, p, catalog[p]['name'], catalog[p]['c1'], catalog[p]['c2'], reason,
                          '|'.join(f'{s}:{n}' for s, n in audit_by_place.get(p, [])), '|'.join(reverse_singles.get(p, [])[:10]),
                          origin_cells[p], cand_appear[p], runs['A']['expo'][p], '좌표 대조 불가 — 검색순위에 좌표 없음'])
        urows.sort(key=lambda r: -(r[8] + r[9]))
        write_csv(os.path.join(run_dir, f'scale_unknown_{slug}.csv'),
                  ['region', 'place_id', 'place_name', 'c1', 'c2', 'reason', 'search_rows_touching', 'similar_search_rows', 'crowded_requests_as_origin',
                   'qualified_appearances_as_candidate', 'exposures_A', 'coordinate_check'], urows)
        unknown_reasons = dict(Counter(r[5] for r in urows))

    for name in M:
        m = M[name]
        line = f'  {name:15s} 3곳 {m["full3_count"]}/{N} ({pct(m["full3_rate"], 2)}) · 고유 {m["distinct_places"]} · 고정률 {pct(m["fixed_first_pool3"])}/{pct(m["fixed_all"])}'
        if 's2l_exposures' in m:
            line += (f' · 소형→대형 노출 {m["s2l_exposures"]} ({pct(m["s2l_exposure_rate"], 2)}) · 요청 {m["s2l_requests"]}/{m["small_origin_requests"]}'
                     f' · 매칭 {pct(m["grade_match_rate_targets"])} · 원래 미상 {pct(m["origin_unknown_rate"])} · 후보 미상 {pct(m["candidate_unknown_rate_qualified"])}')
        if 'top3_changed_count' in m:
            line += f' · 차단 {m["blocked_candidates"]} · 상위3 변경 {m["top3_changed_count"]} · 3곳 깨짐 {m["full3_broken_by_gate"]} (원래 부족 {m["full3_short_before_gate"]}) · 위반 {m["rule_violations"]}'
        print(line)
    if judge: print('  판단 ' + json.dumps(judge, ensure_ascii=False))
    csv_info = None
    if found:
        csv_info = {k: found[k] for k in ('folder', 'file', 'period', 'sha256')}; csv_info['rows'] = len(found['rows'])
    search_all = {p: s[1]['count'] for p, s in place_state.items() if s[1] is not None}      # 예측 없는 장소까지 (발견 추천 실험용)
    return {'_internals': {'cells': cells, 'catalog': catalog, 'grades': G_after, 'search': search_after, 'targets': targets,
                           'linked': linked, 'quiet': quiet, 'rel_static': rel_static, 'reg_static': reg_static, 'dates': dates,
                           'search_all': search_all, 'status': status, 'grade_info': info_after},
            'label': label, 'catalog': len(catalog), 'linked': len(linked), 'targets': len(targets), 'dates': [dates[0], dates[-1], len(dates)] if dates else [],
            'requests': N, 'csv': csv_info, 'region_mismatch_rows': sgg_mismatch, 'grade_info_after': info_after, 'grade_info_before': info_before,
            'link_row_status': dict(Counter(s[0] for s in row_state.values())), 'link_place_status': dict(Counter(s[0] for s in place_state.values())),
            'related': {'origins': len(related_by), 'names': len(all_rel), 'resolved': sum(bool(resolve.get(n)) for n in all_rel)},
            'funnel_both_sources_ge3': dict(fun['all_req3']), 'metrics': M, 'judge': judge, 'impact_requests': n_impact,
            'unknown_reasons': unknown_reasons, 'diagnosis_source': D.get('source')}

# ── 실행 ───────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('regions', nargs='*', default=list(REGIONS))
    ap.add_argument('--snapshot', help='이전 실행 폴더 — 그 스냅샷으로 공사·서버 호출 없이 다시 계산')
    ap.add_argument('--sims', type=int, default=40)
    args = ap.parse_args()
    today = datetime.date.today()
    run_id = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    run_dir = os.path.join(HERE, 'b2-runs', run_id); os.makedirs(run_dir, exist_ok=False)
    snap_dir = os.path.join(run_dir, 'snapshots'); os.makedirs(snap_dir)
    meta = {'run_id': run_id, 'started': datetime.datetime.now().isoformat(timespec='seconds'), 'seed': SEED, 'sims': args.sims,
            'snapshot_reused_from': args.snapshot, 'regions': {}, 'related_base_month': '202504', 'python': platform.python_version(),
            'constants': {'MIN_GAIN': MIN_GAIN, 'MAX_KM': MAX_KM, 'PENALTY_PER_KM': PENALTY_PER_KM, 'WEIGHTS': [W_Q, W_P], 'CROWDED_BELOW': CROWDED_BELOW,
                          'POOL': POOL, 'BIAS': BIAS, 'LIMIT': LIMIT, 'GRADE_TOP': TOP, 'GRADE_MID': MID,
                          'CRITERIA': {'full3_drop_pp': CRIT_FULL3_DROP_PP, 'distinct_drop_pct': CRIT_DISTINCT_DROP_PCT, 'fixed_rise_pp': CRIT_FIXED_RISE_PP}}}
    try:
        meta['git_commit'] = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        meta['git_dirty_files'] = len([l for l in subprocess.run(['git', 'status', '--porcelain'], cwd=ROOT, capture_output=True, text=True).stdout.splitlines() if l])
    except OSError:
        pass
    meta['code_sha256'] = {f: sha256(os.path.join(HERE, f)) for f in ('search_rank_b2.py', 'SearchRankMatch.java', 'NameLink.java', 'NameKeys.java')}
    results = {}
    for slug in args.regions:
        found = find_csv(REGIONS[slug][0])
        S, hashes = load_or_fetch(slug, args.snapshot, snap_dir, today)
        results[slug] = analyze(slug, S, found, run_dir, args.sims)
        meta['regions'][slug] = {'snapshot_sha256': hashes, 'search_csv': results[slug]['csv'], 'forecast_window': results[slug]['dates'],
                                 'diagnosis_source': results[slug]['diagnosis_source']}
    rows = []
    for slug, R in results.items():
        M, J = R['metrics'], R['judge']
        A, B = M['A'], M.get('B2')
        g = lambda m, k: m.get(k, '') if m else ''
        rows.append([R['label'], 'O' if R['csv'] else 'X', R['requests'], g(B, 'grade_match_rate_targets'), g(B, 'origin_unknown_rate'), g(B, 'candidate_unknown_rate_qualified'),
                     A.get('s2l_exposures', ''), A.get('s2l_exposure_rate', ''), g(B, 's2l_exposures'), g(B, 's2l_exposure_rate'),
                     A['full3_rate'], g(B, 'full3_rate'), J.get('c2_full3_drop_pp', ''), J.get('c2_full3_lost_requests', ''), J.get('c2_allowed_lost_requests', ''),
                     A['distinct_places'], g(B, 'distinct_places'), J.get('c3_distinct_drop_pct', ''), g(B, 'top3_changed_rate'),
                     A['max_place_exposure_rate'], g(B, 'max_place_exposure_rate'), A['fixed_first_pool3'], g(B, 'fixed_first_pool3'), A['fixed_all'], g(B, 'fixed_all'),
                     g(B, 'blocked_candidates'), g(B, 'full3_broken_by_gate'), g(B, 'full3_short_before_gate'), g(B, 'unknown_bypass_exposure_rate'),
                     J.get('c5_rule_violations', ''), J.get('c1_s2l_blocked', ''), J.get('c2_pass', ''), J.get('c3_pass', ''), J.get('c4_pass', ''), J.get('c5_pass', '')])
    write_csv(os.path.join(run_dir, 'regions_A_vs_B2.csv'),
              ['region', 'search_csv', 'crowded_requests', 'grade_match_rate', 'origin_unknown_rate', 'candidate_unknown_rate', 's2l_exposures_A', 's2l_rate_A',
               's2l_exposures_B2', 's2l_rate_B2', 'full3_rate_A', 'full3_rate_B2', 'full3_drop_pp', 'full3_lost_requests', 'allowed_lost_requests_at_1.5pp',
               'distinct_A', 'distinct_B2', 'distinct_drop_pct', 'top3_changed_rate', 'max_place_exposure_A', 'max_place_exposure_B2',
               'fixed_first_pool3_A', 'fixed_first_pool3_B2', 'fixed_all_A', 'fixed_all_B2', 'blocked_candidates', 'full3_broken_by_B2', 'short_before_B2',
               'unknown_bypass_exposure_rate', 'rule_violations', 'pass_c1_s2l_blocked', 'pass_c2_full3', 'pass_c3_distinct', 'pass_c4_fixed', 'pass_c5_rules'], rows)
    meta['finished'] = datetime.datetime.now().isoformat(timespec='seconds')
    json.dump(meta, io.open(os.path.join(run_dir, 'metadata.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
    json.dump({s: {k: v for k, v in r.items() if not k.startswith('_')} for s, r in results.items()},
              io.open(os.path.join(run_dir, 'summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
    print(f'\n결과 → {run_dir}')

if __name__ == '__main__':
    main()
