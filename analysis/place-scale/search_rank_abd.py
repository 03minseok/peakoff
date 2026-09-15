# -*- coding: utf-8 -*-
"""PLACE OFF 규모 역전 방지 — A(지금) · B(검색량 규모 관문) · D(연관 빈도 규모 관문)를 지역마다 같은 칸에서 맞댄다.

  1. 이름 연결 감사   검색순위 행 → 카탈로그 장소. 서비스 매처 결과를 서비스 정규화 · 분류 매핑으로 검증하고,
                     모호한 것은 확정하지 않고 감사 목록에 남긴다. 연결 전(서비스 매처 + 최댓값)과 후를 모두 잰다.
  2. 규모 등급        같은 시군구 안 순위 — 상위 20% = 3 · 중간 40% = 2 · 하위 40% = 1 · 미상 = 0.
                     동률은 같은 등급이다(경계값 이상이면 위 등급).
  3. 관문            원래 장소 등급 > 0 AND 후보 등급 > 0 AND 후보 등급 > 원래 장소 등급 → 후보 제외.
                     미상은 판단을 보류하고 통과시킨다. 규모는 점수에 넣지 않는다.
  4. 재현            서비스 순서 그대로 — 연관·지역 후보 → 자기 자신·중복 · 분류 · 15km · 그날 자료 → [관문] → +5 → 70:30
                     → 출처별 한 자리 보장 → WeightedPicker(Pool 3 · 1.2) → 재정렬 없음. 코스 중복 제외(exclude)는 재현하지 않는다.

⚠️ 검색건수는 방문 수가 아니다. 데이터랩 CSV는 실험 자료다 — 서비스는 이 파일도 CSV도 읽지 않는다.
⚠️ 이름 매칭·정규화는 전부 서비스의 PlaceNameMatcher다 (SearchRankMatch · NameLink · NameKeys).
⚠️ 결과 파일에 인증키·요청 URL을 쓰지 않는다.

실행: 백엔드를 실데이터 모드로 띄운 채
      python analysis/place-scale/search_rank_abd.py seogwipo gyeongju chungju
      (지역마다 Downloads 아래 "<시군구>_..._데이터랩_다운로드" 폴더의 검색순위 CSV를 찾는다. 없으면 B는 건너뛴다)
"""
import csv, datetime, glob, io, json, math, os, random, re, statistics as st, subprocess, sys, tempfile, time, urllib.error, urllib.request
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
KEY = re.search(r'service-key:\s*"([^"]+)"',
    io.open(os.path.join(ROOT, 'backend/src/main/resources/application-local.yml'), encoding='utf-8').read()).group(1)
KTO = 'https://apis.data.go.kr/B551011'
COMMON = f'?serviceKey={KEY}&MobileOS=ETC&MobileApp=PEAKOFF&_type=json'
API = os.environ.get('PEAKOFF_API', 'http://localhost:8080/api')
WORK = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank'); os.makedirs(WORK, exist_ok=True)
OUT = os.path.join(HERE, 'search-rank-results'); os.makedirs(OUT, exist_ok=True)
CLASSES = os.path.join(ROOT, 'backend/build/classes/java/main')

# SupportedRegion 그대로
REGIONS = {
    'seogwipo': {'label': '서귀포시', 'legal': '5013000000', 'tour': '5013000000', 'name': '제주특별자치도 서귀포시'},
    'gyeongju': {'label': '경주시', 'legal': '4713000000', 'tour': '4713000000', 'name': '경상북도 경주시'},
    'chungju': {'label': '충주시', 'legal': '4313000000', 'tour': '4313000000', 'name': '충청북도 충주시'},
}
ANNOUNCE = {'HS', 'NA', 'VE', 'LS', 'EX', 'EV'}
MIN_GAIN = 5; MAX_KM = 15.0; PENALTY_PER_KM = 5.0; W_Q = 70; W_P = 30      # AlternativeStandard · RecommendationScorer · ScoreWeights.DEFAULT
CROWDED_BELOW = 35; POOL = 3; BIAS = 1.2; LIMIT = 3; SIMS = 40            # CongestionLevel · WeightedPicker · AlternativeSheet
TOP, MID = 0.20, 0.60                                                      # 상위 20% · 중간 40% · 하위 40%
CATEGORY_MIN = 30                                                          # 카테고리별 등급을 낼 최소 표본
SEED = 20260914

# 데이터랩 중분류 → 서비스 대분류 (기타관광은 무엇이든 될 수 있어 전부 허용). 정규화 이름이 같지 않은 연결만 이 표로 거른다.
MID_TO_C1 = {'자연관광': {'NA'}, '문화관광': {'VE', 'EX'}, '역사관광': {'HS', 'VE'}, '체험관광': {'EX'},
             '레저스포츠': {'LS', 'EX'}, '쇼핑': {'SH'}, '음식': {'FD'}, '숙박': {'AC'}}
# 모호한 후보를 좁힐 때만 쓰는 소분류 → 서비스 중분류
SMALL_TO_C2 = {'자연경관(산)': {'NA01'}, '자연관광(산)': {'NA01'}, '자연경관(하천/해양)': {'NA02'}, '자연생태': {'NA03'}, '자연공원': {'NA04'}}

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

def api_post(path, payload):
    def send():
        req = urllib.request.Request(API + path, data=json.dumps(payload).encode('utf-8'),
                                     headers={'Content-Type': 'application/json'}, method='POST')
        return json.loads(urllib.request.urlopen(req, timeout=180).read().decode('utf-8'))['data']
    return with_retry(send)

def diagnose(slug, date, ids):
    """장소 → ('linked', 한적도|None) · ('not_linked', None) · ('not_target', None)"""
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

def weighted_pick(pool):
    top = sorted(pool, key=lambda x: -x[0])[:POOL]
    weights = [max(x[0], 1) ** BIAS for x in top]
    roll = random.random() * sum(weights)
    for x, w in zip(top, weights):
        roll -= w
        if roll <= 0: return x
    return top[-1]

def service_draw(related, regional):
    drawn = []
    for pool in (related, regional):
        if pool and len(drawn) < LIMIT: drawn.append(weighted_pick(pool))
    rest = [x for x in related + regional if x not in drawn]
    while len(drawn) < LIMIT and rest:
        picked = weighted_pick(rest); drawn.append(picked); rest.remove(picked)
    return drawn

def ratio(n, d): return n / d if d else None
def fmt(v, pct=True, digits=1):
    if v is None: return '-'
    return f'{100 * v:.{digits}f}%' if pct else f'{v:.{digits}f}'

def grade_by_value(values, top=TOP, mid=MID):
    """{장소: 값} → {장소: 3|2|1}. 동률은 같은 등급 — 경계 위치의 값 이상이면 위 등급."""
    if not values: return {}, {}
    vs = sorted(values.values(), reverse=True); n = len(vs)
    top_cut, mid_cut = vs[math.ceil(top * n) - 1], vs[math.ceil(mid * n) - 1]
    grades = {p: 3 if v >= top_cut else 2 if v >= mid_cut else 1 for p, v in values.items()}
    info = {'n': n, 'distinct': len(set(vs)), 'top_cut': top_cut, 'mid_cut': mid_cut,
            'tie_at_top': vs.count(top_cut), 'tie_at_mid': vs.count(mid_cut),
            'largest_tie': max(Counter(vs).values()), 'shares': {g: sum(x == g for x in grades.values()) / n for g in (3, 2, 1)}}
    return grades, info

def find_csv(label):
    files = []
    for path in glob.glob(os.path.expanduser(f'~/Downloads/*{label}*데이터랩*/*지역별 관광지 검색순위.csv')):
        with io.open(path, encoding='utf-8-sig') as f:
            rows = list(csv.DictReader(f))
        if len({r['중분류 카테고리'] for r in rows}) >= 3:                       # 한 분류만 받은 파일은 쓰지 않는다
            files.append((os.path.basename(path), path, rows))
    return max(files) if files else None

# ── 지역 하나 ───────────────────────────────────────────────────────────
def run_region(slug):
    R = REGIONS[slug]; label = R['label']; today = datetime.date.today()
    area, signgu, regn, lsig = R['legal'][:2], R['legal'][:5], R['tour'][:2], R['tour'][2:5]
    region_args = (R['legal'], R['tour'], R['name'])
    tag = lambda k: os.path.join(WORK, f'{slug}-{k}')
    print(f'\n{"#" * 100}\n# {label}\n{"#" * 100}', flush=True)

    catalog = {}
    for it in kto('KorService2/areaBasedList2', f'&numOfRows=5000&pageNo=1&arrange=A&lDongRegnCd={regn}&lDongSignguCd={lsig}'):
        cid, title = str(it.get('contentid', '')).strip(), (it.get('title') or '').strip()
        try: x, y = float(it.get('mapx')), float(it.get('mapy'))
        except (TypeError, ValueError): continue
        c1 = (it.get('lclsSystm1') or '').strip()
        if not cid or not title or not c1 or not (33.0 <= y <= 38.7 and 124.5 <= x <= 132.0): continue
        catalog[cid] = {'name': title, 'xy': (y, x), 'c1': c1, 'c2': (it.get('lclsSystm2') or '').strip()}
    by_name = {}
    for pid, p in catalog.items(): by_name.setdefault(p['name'], pid)              # RegionCatalog.byName

    cache = tag(f'quiet-{today.isoformat()}.json')
    if os.path.exists(cache):
        C = json.load(io.open(cache, encoding='utf-8'))
    else:
        cn = kto('TatsCnctrRateService/tatsCnctrRatedList', f'&numOfRows=10000&pageNo=1&areaCd={area}&signguCd={signgu}')
        dates = sorted({f'{d[:4]}-{d[4:6]}-{d[6:8]}' for d in (str(it['baseYmd']).strip() for it in cn) if d >= today.strftime('%Y%m%d')})
        probe = dates[1] if len(dates) > 1 else (today + datetime.timedelta(days=1)).isoformat()
        status = {pid: s for pid, (s, _) in diagnose(slug, probe, list(catalog)).items()}
        linked0 = [p for p in catalog if status.get(p) == 'linked']
        quiet = defaultdict(dict)
        for d in dates:
            for pid, (s, v) in diagnose(slug, d, linked0).items():
                if v is not None: quiet[pid][d] = v
        C = {'dates': dates, 'probe': probe, 'status': status, 'quiet': quiet,
             'forecast_names': sorted({(it.get('tAtsNm') or '').strip() for it in cn})}
        json.dump(C, io.open(cache, 'w', encoding='utf-8'), ensure_ascii=False)
    dates, status, quiet = C['dates'], C['status'], defaultdict(dict, C['quiet'])
    linked = [p for p in catalog if status.get(p) == 'linked']
    targets = [p for p in linked if catalog[p]['c1'] in ANNOUNCE]
    print(f'카탈로그 {len(catalog)} · 집중률에 이어진 장소 {len(linked)} (자료 없음 안내 분류 {len(targets)}) · 예측 창 {dates[0]}~{dates[-1]} ({len(dates)}일)')

    # ── 연관 빈도 (D) ──────────────────────────────────────────────────
    grouped = defaultdict(list)
    for it in kto('TarRlteTarService1/areaBasedList1', f'&numOfRows=20000&pageNo=1&baseYm=202504&areaCd={area}&signguCd={signgu}'):
        o, r = (it.get('tAtsNm') or '').strip(), (it.get('rlteTatsNm') or '').strip()
        if o and r and str(it.get('rlteSignguCd', '')).strip() == signgu: grouped[o].append(it)   # KtoRelatedClient.fetch
    def rank_of(it):
        try: return int(it.get('rlteRank'))
        except (TypeError, ValueError): return 10 ** 9
    related_by = {o: list(dict.fromkeys(it['rlteTatsNm'].strip() for it in sorted(rows, key=rank_of))) for o, rows in grouped.items()}
    all_rel = sorted({n for names in related_by.values() for n in names})
    write_lines(tag('cat.txt'), list(by_name)); write_lines(tag('rel.txt'), all_rel)
    java('NameLink.java', tag('cat.txt'), tag('rel.txt'), tag('rel-out.tsv'), *region_args)
    resolve = {q: h for q, h in read_tsv(tag('rel-out.tsv'))}
    write_lines(tag('origins.txt'), list(related_by)); write_lines(tag('linked-names.txt'), sorted({catalog[p]['name'] for p in linked}))
    java('NameLink.java', tag('origins.txt'), tag('linked-names.txt'), tag('origin-out.tsv'), *region_args)
    origin_link = {q: h for q, h in read_tsv(tag('origin-out.tsv'))}
    freq = Counter()
    for o, names in related_by.items():
        for pid in {by_name.get(resolve.get(n, '')) for n in names} - {None}: freq[pid] += 1
    freq_values = {p: freq[p] for p in linked if freq[p] > 0}
    D_grade, D_info = grade_by_value(freq_values)
    print(f'연관 응답: 기준 관광지 {len(related_by)} · 연관 이름 {len(all_rel)} (카탈로그에 이어짐 {sum(bool(resolve.get(n)) for n in all_rel)})'
          f' · 빈도>0 장소(집중률 이어짐) {len(freq_values)} · 서로 다른 값 {D_info.get("distinct")} · 경계 {D_info.get("top_cut")}/{D_info.get("mid_cut")}'
          f' · 경계 동률 {D_info.get("tie_at_top")}/{D_info.get("tie_at_mid")} · 등급 비율 {D_info.get("shares")}')

    # ── 검색순위 (B) · 이름 연결 감사 ──────────────────────────────────
    found = find_csv(label)
    B_before = B_after = B_cat = {}; search_after = {}; search_before = {}; audit_rows = []; link_info = {}; B_info = {}
    if found:
        fname, path, raw = found
        ranks = [{'row': i, 'rank': int(r['순위']), 'name': r['관광지명'].strip(), 'count': int(r['검색건수']),
                  'mid': r['중분류 카테고리'], 'small': r['소분류 카테고리']} for i, r in enumerate(raw)]
        io.open(tag('catalog.tsv'), 'w', encoding='utf-8').write(''.join(f'{pid}\t{p["name"]}\n' for pid, p in catalog.items()))
        io.open(tag('rank.tsv'), 'w', encoding='utf-8').write(''.join(f'{r["row"]}\t{r["name"]}\n' for r in ranks))
        java('SearchRankMatch.java', tag('catalog.tsv'), tag('rank.tsv'), tag('forward.tsv'), tag('reverse.tsv'), *region_args)
        forward = {int(row): (hit, [s for s in singles.split('|') if s]) for row, hit, singles in read_tsv(tag('forward.tsv'))}
        write_lines(tag('keys-in.txt'), sorted({r['name'] for r in ranks} | {p['name'] for p in catalog.values()}))
        java('NameKeys.java', *region_args, tag('keys-in.txt'), tag('keys-out.tsv'))
        norm = {n: k for n, k in read_tsv(tag('keys-out.tsv'))} if os.path.getsize(tag('keys-out.tsv')) else {}
        norm = defaultdict(str, norm)

        # 연결 전: 서비스 매처 결과 그대로 + 여러 행이면 최댓값 (4절 방식)
        before_rows = defaultdict(list)
        for r in ranks:
            hit = forward[r['row']][0]
            if hit: before_rows[by_name[hit]].append(r)
        search_before = {p: max(x['count'] for x in rows) for p, rows in before_rows.items() if p in linked}

        # 연결 후: 행 단위 판정 → 장소 단위 판정
        def cat_ok(r, p): return r['mid'] == '기타관광' or catalog[p]['c1'] in MID_TO_C1.get(r['mid'], set())
        row_state = {}
        for r in ranks:
            hit, singles = forward[r['row']]
            if hit:
                pid = by_name[hit]; exact = norm[r['name']] == norm[catalog[pid]['name']]
                state = 'CONFIRMED_SERVICE_EXACT' if exact else 'CONFIRMED_SERVICE_CONTAINS' if cat_ok(r, pid) else 'AUDIT_CATEGORY_MISMATCH'
                row_state[r['row']] = (state, pid, exact, [])
                continue
            pool = list(dict.fromkeys(by_name[s] for s in singles))
            narrowed = [p for p in pool if cat_ok(r, p)]
            if len(narrowed) > 1 and r['small'] in SMALL_TO_C2:
                finer = [p for p in narrowed if catalog[p]['c2'] in SMALL_TO_C2[r['small']]]
                if finer: narrowed = finer
            if len(narrowed) == 1:
                pid = narrowed[0]
                row_state[r['row']] = ('CONFIRMED_CATEGORY', pid, norm[r['name']] == norm[catalog[pid]['name']], pool)
            elif len(narrowed) > 1: row_state[r['row']] = ('AUDIT_AMBIGUOUS', None, False, pool)
            else: row_state[r['row']] = ('NONE', None, False, pool)
        place_rows = defaultdict(list)
        for r in ranks:
            state, pid, exact, _ = row_state[r['row']]
            if state.startswith('CONFIRMED'): place_rows[pid].append(r)
        place_state = {}
        for pid, rows in place_rows.items():
            if len(rows) == 1: place_state[pid] = ('CONFIRMED', rows[0])
            else:
                exact_rows = [r for r in rows if row_state[r['row']][2]]
                place_state[pid] = ('CONFIRMED_EXACT_AMONG_MULTI', exact_rows[0]) if len(exact_rows) == 1 else ('AUDIT_MULTI', None)
        search_after = {p: s[1]['count'] for p, s in place_state.items() if s[1] is not None and p in linked}
        chosen_mid = {p: s[1]['mid'] for p, s in place_state.items() if s[1] is not None}

        squeeze = lambda s: re.sub(r'[\s\[\]\(\)·‧,]', '', s)
        for r in ranks:
            state, pid, exact, pool = row_state[r['row']]
            hint = ''
            if r['rank'] <= 50 and (pid is None or status.get(pid) != 'linked'):
                hint = '|'.join(n for n in C['forecast_names'] if len(squeeze(r['name'])) >= 2 and
                                (squeeze(r['name']) in squeeze(n) or squeeze(n) in squeeze(r['name'])))[:200]
            audit_rows.append({
                'region': label, 'rank': r['rank'], 'search_name': r['name'], 'datalab_mid': r['mid'], 'datalab_small': r['small'],
                'search_count': r['count'], 'service_matcher_hit': forward[r['row']][0],
                'single_candidates': '|'.join(catalog[p]['name'] for p in pool) if pool else '|'.join(forward[r['row']][1]),
                'row_status': state, 'normalized_exact': exact if pid else '', 'place_id': pid or '',
                'place_name': catalog[pid]['name'] if pid else '', 'place_c1': catalog[pid]['c1'] if pid else '',
                'place_c2': catalog[pid]['c2'] if pid else '', 'forecast_linked': status.get(pid, '') if pid else '',
                'place_status': place_state.get(pid, ('',))[0] if pid else '',
                'used_for_grade': bool(pid and place_state.get(pid, (None, None))[1] is r and pid in linked),
                'forecast_name_hint_rough': hint})
        B_before, _ = grade_by_value(search_before)
        B_after, B_info = grade_by_value(search_after)
        # 카테고리별 등급(민감도) — 데이터랩 중분류 표본이 30곳 이상이면 그 안에서, 아니면 시군구 등급
        mid_groups = defaultdict(dict)
        for p, v in search_after.items(): mid_groups[chosen_mid[p]][p] = v
        B_cat = {}
        for g, vals in mid_groups.items():
            B_cat.update(grade_by_value(vals)[0] if len(vals) >= CATEGORY_MIN else {p: B_after[p] for p in vals})
        link_info = {
            'file': fname, 'rows': len(ranks),
            'before_matched': sum(p in search_before for p in targets) / len(targets),
            'after_matched': sum(p in search_after for p in targets) / len(targets),
            'row_status': dict(Counter(s[0] for s in row_state.values())),
            'place_status': dict(Counter(s[0] for s in place_state.values())),
            'mid_groups': {g: len(v) for g, v in mid_groups.items()},
            'gained': [catalog[p]['name'] for p in search_after if p not in search_before],
            'lost': [catalog[p]['name'] for p in search_before if p not in search_after]}
        print(f'검색순위 {fname} ({len(ranks)}행) · 매칭률 연결 전 {fmt(link_info["before_matched"])} → 후 {fmt(link_info["after_matched"])}')
        print(f'  행 판정 {link_info["row_status"]}\n  장소 판정 {link_info["place_status"]}')
        print(f'  연결 후 새로 이어진 예측 대상: {link_info["gained"]}\n  연결 후 빠진 예측 대상(감사로 보류): {link_info["lost"]}')
        print(f'  등급 경계 {B_info["top_cut"]}/{B_info["mid_cut"]} · 등급 비율 {B_info["shares"]} · 데이터랩 중분류 표본 {link_info["mid_groups"]}')
    else:
        print(f'⚠️ {label} 검색순위 CSV(전체 분류)가 없다 — B와 검색량 잣대 지표는 비운다')

    # ── 칸 ─────────────────────────────────────────────────────────────
    near = {o: [(c, km(catalog[o]['xy'], catalog[c]['xy'])) for c in linked
                if c != o and compatible(catalog[o], catalog[c]) and km(catalog[o]['xy'], catalog[c]['xy']) <= MAX_KM] for o in linked}
    rel_static = {}
    for o in linked:
        out, taken, oname = [], set(), origin_link.get(catalog[o]['name'], '')
        for n in (related_by.get(oname, []) if oname else []):
            c = by_name.get(resolve.get(n, ''))
            if c is None or c == o or c in taken: continue
            taken.add(c)
            if not compatible(catalog[o], catalog[c]): continue
            dist = km(catalog[o]['xy'], catalog[c]['xy'])
            if dist <= MAX_KM: out.append((c, dist))
        rel_static[o] = out
    # 관문은 +5 앞이다. 관문과 +5는 서로 독립인 거르기라 순서를 바꿔도 남는 후보는 같다 — 여기서는 +5를 먼저 걸어 둔다.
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
    print(f'붐빔 칸 {len(cells)} (장소×날짜)')

    def simulate(grade, subset=None, a_exposed=None):
        random.seed(SEED)
        blocked = (lambda o, c: False) if grade is None else \
            (lambda o, c: grade.get(o, 0) > 0 and grade.get(c, 0) > 0 and grade[c] > grade[o])
        m = Counter(); fixed_all, fixed_first3 = [], []; expo = Counter(); pairs = Counter(); qual = []; dist = []
        exposed_by_cell = {}; removed_pairs = Counter()
        for i, (o, d, oq, rel, reg) in enumerate(cells):
            if subset is not None and i not in subset: continue
            rel2 = [x for x in rel if not blocked(o, x[1])]; reg2 = [x for x in reg if not blocked(o, x[1])]
            removed = {x[1] for x in rel + reg} - {x[1] for x in rel2 + reg2}
            for c in removed: removed_pairs[(o, c)] += 1
            n = len(rel2) + len(reg2)
            m['cells'] += 1; m['any'] += n > 0; m['full'] += n >= LIMIT
            m['qualified'] += len(rel) + len(reg); m['removed'] += len(removed)
            if a_exposed is not None and removed & a_exposed.get(i, set()): m['changed'] += 1
            if n == 0: continue
            firsts = Counter(); seen = set()
            for _ in range(SIMS):
                drawn = service_draw(rel2, reg2); firsts[drawn[0][1]] += 1
                for s, c, qc, dd in drawn:
                    expo[c] += 1; pairs[(o, c)] += 1; qual.append(qc); dist.append(dd); seen.add(c)
            exposed_by_cell[i] = seen
            rate = max(firsts.values()) / SIMS; fixed_all.append(rate)
            if len(rel2 or reg2) >= POOL: fixed_first3.append(rate)
        return {'m': m, 'fixed_all': fixed_all, 'fixed_first3': fixed_first3, 'expo': expo, 'pairs': pairs,
                'qual': qual, 'dist': dist, 'exposed_by_cell': exposed_by_cell, 'removed_pairs': removed_pairs}

    def metrics(r, own):
        m, pairs = r['m'], r['pairs']; total = sum(pairs.values())
        def s2l(g): return ratio(sum(v for (o, c), v in pairs.items() if g.get(o) == 1 and g.get(c) == 3), total) if g else None
        def cand_unknown(g): return ratio(sum(v for (o, c), v in pairs.items() if not g.get(c)), total) if g is not None else None
        both = [(o, c, v) for (o, c), v in pairs.items() if o in search_after and c in search_after]
        nb = sum(v for *_, v in both)
        cells_in = [cells[i] for i in range(len(cells))]
        def origin_unknown(g):
            idx = [i for i in range(len(cells)) if i in r['exposed_by_cell'] or True]
            return ratio(sum(not g.get(cells[i][0]) for i in idx), len(idx)) if g is not None else None
        top10 = sum(v for _, v in r['expo'].most_common(10))
        return {
            'signal_coverage_targets': ratio(sum(bool(own.get(p)) for p in targets), len(targets)) if own is not None else None,
            'origin_unknown_own': origin_unknown(own) if own is not None else None,
            'candidate_unknown_own': cand_unknown(own) if own is not None else None,
            'origin_unknown_search': origin_unknown(B_after) if B_after else None,
            'candidate_unknown_search': cand_unknown(B_after) if B_after else None,
            'origin_unknown_freq': origin_unknown(D_grade), 'candidate_unknown_freq': cand_unknown(D_grade),
            'more_searched': ratio(sum(v for o, c, v in both if search_after[c] > search_after[o]), nb) if B_after else None,
            'small_to_large_search': s2l(B_after) if B_after else None,
            'small_to_large_freq': s2l(D_grade),
            'any_candidate': ratio(m['any'], m['cells']), 'full3': ratio(m['full'], m['cells']),
            'fixed_first_pool3': st.mean(r['fixed_first3']) if r['fixed_first3'] else None,
            'fixed_all': st.mean(r['fixed_all']) if r['fixed_all'] else None,
            'distinct_exposed': len(r['expo']), 'top10_exposure_share': ratio(top10, total),
            'gate_removed_candidates': m['removed'], 'gate_removed_share_of_qualified': ratio(m['removed'], m['qualified']),
            'cells_result_changed': ratio(m['changed'], m['cells']),
            'mean_candidate_quietness': st.mean(r['qual']) if r['qual'] else None,
            'mean_distance_km': st.mean(r['dist']) if r['dist'] else None,
            'exposures': total, 'cells': m['cells']}

    plans = [('A', None, None), ('D', D_grade, D_grade)]
    if B_after: plans[1:1] = [('B_before_link', B_before, B_before), ('B', B_after, B_after)]
    runs = {}
    runs['A'] = simulate(None)
    a_exp = runs['A']['exposed_by_cell']
    for name, g, _ in plans[1:]: runs[name] = simulate(g, a_exposed=a_exp)
    if B_after: runs['B_category_grade'] = simulate(B_cat, a_exposed=a_exp)
    own_of = {'A': None, 'D': D_grade, 'B_before_link': B_before, 'B': B_after, 'B_category_grade': B_cat}
    M = {name: metrics(r, own_of[name]) for name, r in runs.items()}
    for name in M:
        M[name]['delta_quietness_vs_A'] = (M[name]['mean_candidate_quietness'] or 0) - (M['A']['mean_candidate_quietness'] or 0)
        M[name]['delta_distance_vs_A'] = (M[name]['mean_distance_km'] or 0) - (M['A']['mean_distance_km'] or 0)

    keys = ['signal_coverage_targets', 'origin_unknown_own', 'candidate_unknown_own', 'more_searched', 'small_to_large_search',
            'small_to_large_freq', 'any_candidate', 'full3', 'fixed_first_pool3', 'fixed_all', 'distinct_exposed', 'top10_exposure_share',
            'gate_removed_candidates', 'gate_removed_share_of_qualified', 'cells_result_changed', 'mean_candidate_quietness',
            'delta_quietness_vs_A', 'mean_distance_km', 'delta_distance_vs_A']
    for name in M:
        print(f'  {name:17s} ' + ' · '.join(
            f'{k}={fmt(M[name][k], pct=k not in ("distinct_exposed", "gate_removed_candidates", "mean_candidate_quietness", "delta_quietness_vs_A", "mean_distance_km", "delta_distance_vs_A"))}'
            for k in keys))

    with io.open(os.path.join(OUT, f'compare_{slug}.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerow(['region', 'plan'] + keys + ['exposures', 'cells'])
        for name in M: w.writerow([label, name] + [M[name][k] for k in keys] + [M[name]['exposures'], M[name]['cells']])

    with io.open(os.path.join(OUT, f'exposure_{slug}.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['region', 'place_id', 'place_name', 'c1', 'c2', 'search_count', 'search_grade', 'related_freq', 'freq_grade']
                   + [f'exposures_{n}' for n in runs])
        for p in sorted(set().union(*[r['expo'] for r in runs.values()]), key=lambda p: -runs['A']['expo'][p]):
            w.writerow([label, p, catalog[p]['name'], catalog[p]['c1'], catalog[p]['c2'], search_after.get(p, ''), B_after.get(p, 0) if B_after else '',
                        freq[p], D_grade.get(p, 0)] + [runs[n]['expo'][p] for n in runs])

    if audit_rows:
        with io.open(os.path.join(OUT, f'link_audit_{slug}.csv'), 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(audit_rows[0])); w.writeheader(); w.writerows(audit_rows)

    # ── 카테고리 민감도 ─────────────────────────────────────────────────
    sens = {}
    blocked_rows = []
    for plan in [n for n in ('B', 'D') if n in runs]:
        rp = runs[plan]['removed_pairs']; g = own_of[plan]
        tot = sum(rp.values())
        diff_c1 = sum(v for (o, c), v in rp.items() if catalog[o]['c1'] != catalog[c]['c1'])
        sens[f'{plan}_blocked_cell_pairs'] = tot
        sens[f'{plan}_blocked_unique_pairs'] = len(rp)
        sens[f'{plan}_blocked_diff_service_c1_share'] = ratio(diff_c1, tot)
        if B_after:
            known_mid = {(o, c): v for (o, c), v in rp.items() if o in chosen_mid and c in chosen_mid}
            sens[f'{plan}_blocked_diff_datalab_mid_share'] = ratio(sum(v for (o, c), v in known_mid.items() if chosen_mid[o] != chosen_mid[c]), sum(known_mid.values()))
        for (o, c), v in rp.most_common():
            blocked_rows.append([label, plan, o, catalog[o]['name'], catalog[o]['c1'], catalog[o]['c2'], c, catalog[c]['name'], catalog[c]['c1'], catalog[c]['c2'],
                                 catalog[o]['c1'] == catalog[c]['c1'], g.get(o, 0), g.get(c, 0), search_after.get(o, ''), search_after.get(c, ''),
                                 chosen_mid.get(o, '') if B_after else '', chosen_mid.get(c, '') if B_after else '', freq[o], freq[c], v])
    if B_after:
        graded = [p for p in B_after]
        sens['B_place_grade_changed_by_category_grade'] = ratio(sum(B_after[p] != B_cat[p] for p in graded), len(graded))
        decisions = changed = 0
        for o, d, oq, rel, reg in cells:
            for x in rel + reg:
                c = x[1]
                if B_after.get(o, 0) and B_after.get(c, 0):
                    decisions += 1
                    changed += (B_after[c] > B_after[o]) != (B_cat[c] > B_cat[o])
        sens['B_gate_decision_changed_by_category_grade'] = ratio(changed, decisions)
        sens['B_gate_decisions_both_known'] = decisions
        for g_name, members in mid_groups.items():
            if len(members) < CATEGORY_MIN: continue
            idx = {i for i, cell in enumerate(cells) if chosen_mid.get(cell[0]) == g_name}
            ra, rb = simulate(None, subset=idx), simulate(B_after, subset=idx)
            ma, mb = metrics(ra, None), metrics(rb, B_after)
            sens[f'subset[{g_name}]_cells'] = len(idx)
            for k in ('small_to_large_search', 'more_searched', 'full3', 'fixed_first_pool3', 'distinct_exposed'):
                sens[f'subset[{g_name}]_A_{k}'] = ma[k]; sens[f'subset[{g_name}]_B_{k}'] = mb[k]
    with io.open(os.path.join(OUT, f'category_sensitivity_{slug}.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerow(['region', 'metric', 'value'])
        for k, v in sens.items(): w.writerow([label, k, v])
    with io.open(os.path.join(OUT, f'blocked_pairs_{slug}.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['region', 'plan', 'origin_id', 'origin_name', 'origin_c1', 'origin_c2', 'candidate_id', 'candidate_name', 'candidate_c1', 'candidate_c2',
                    'same_service_c1', 'origin_grade', 'candidate_grade', 'origin_search', 'candidate_search', 'origin_datalab_mid', 'candidate_datalab_mid',
                    'origin_freq', 'candidate_freq', 'blocked_cells'])
        w.writerows(blocked_rows)
    print('  카테고리 민감도 ' + ' · '.join(f'{k}={v:.3f}' if isinstance(v, float) else f'{k}={v}' for k, v in sens.items()))

    return {'label': label, 'targets': len(targets), 'linked': len(linked), 'cells': len(cells), 'dates': [dates[0], dates[-1], len(dates)],
            'metrics': M, 'link': link_info, 'B_info': B_info, 'D_info': D_info, 'sensitivity': sens,
            'related_origins': len(related_by), 'related_names': len(all_rel)}

summary = {slug: run_region(slug) for slug in (sys.argv[1:] or ['seogwipo', 'gyeongju'])}
json.dump(summary, io.open(os.path.join(WORK, 'abd-summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
print(f'\n요약 → {os.path.join(WORK, "abd-summary.json")} · CSV → {OUT}')
