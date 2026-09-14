# -*- coding: utf-8 -*-
"""검색순위(한국관광 데이터랩 "지역별 관광지 검색순위") 탐색 — 서귀포시 1개 지역.

  실험 1  매칭률  서귀포 집중률 예측 대상(진단 API가 이어진다고 답한 곳)에 검색순위 이름이 몇 곳 닿나

⚠️ 검색건수는 방문 수가 아니다. 제공처가 "검색 활동 기반 동향 — 절대 수치보다 상대 비교"로 쓰라고 했다.
   여기서는 순위(규모 서열)로만 본다.
⚠️ 이름 매칭은 서비스의 PlaceNameMatcher를 그대로 부른다(SearchRankMatch.java). 파이썬은 매칭하지 않는다.
⚠️ 검증용이다. 서비스는 이 파일을 읽지 않고, 이 파일은 서비스 코드를 바꾸지 않는다.

실행: 백엔드를 실데이터 모드로 띄운 뒤
      python analysis/place-scale/search_rank.py  [검색순위 CSV 경로]
"""
import csv, datetime, glob, io, json, os, re, subprocess, sys, tempfile, time, urllib.error, urllib.request
from collections import Counter

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
KEY = re.search(r'service-key:\s*"([^"]+)"',
    io.open(os.path.join(ROOT, 'backend/src/main/resources/application-local.yml'), encoding='utf-8').read()).group(1)
KTO = 'https://apis.data.go.kr/B551011'
COMMON = f'?serviceKey={KEY}&MobileOS=ETC&MobileApp=PEAKOFF&_type=json'
API = os.environ.get('PEAKOFF_API', 'http://localhost:8080/api')
WORK = os.path.join(tempfile.gettempdir(), 'peakoff-search-rank'); os.makedirs(WORK, exist_ok=True)

SLUG, REGN, LSIG = 'seogwipo', '50', '130'        # SupportedRegion.SEOGWIPO (관광정보 법정동 5013000000)
ANNOUNCE = {'HS', 'NA', 'VE', 'LS', 'EX', 'EV'}     # coverage.py 측정 1과 같은 분모 — 서귀포 185곳
CSV_PATH = sys.argv[1] if len(sys.argv) > 1 else glob.glob(os.path.expanduser(
    '~/Downloads/*서귀포시*데이터랩*/*지역별 관광지 검색순위.csv'))[0]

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

def diagnose(date, ids):
    """coverage.py와 같은 판정 — 한적도가 있거나 '날짜만 창 밖'이면 이어진 것."""
    out = {}
    def chunk(part):
        try:
            data = api_post('/courses/diagnose', {'region': SLUG, 'startDate': date, 'nights': 0,
                            'slots': [{'day': 1, 'order': i + 1, 'placeId': p} for i, p in enumerate(part)]})
        except urllib.error.HTTPError:
            if len(part) == 1: out[part[0]] = 'server_missing'; return
            chunk(part[:len(part) // 2]); chunk(part[len(part) // 2:]); return
        for s in data['slots']:
            gap = s.get('gap')
            out[s['place']['id']] = ('linked' if s.get('quietness') is not None or gap == 'DATE_OUT_OF_FORECAST'
                                     else 'not_linked' if gap == 'PLACE_NOT_FORECASTED' else 'not_target')
    for i in range(0, len(ids), 50): chunk(ids[i:i + 50])
    return out

def pct(n, d): return f'{100 * n / d:.1f}%' if d else '-'

# ── 자료 ───────────────────────────────────────────────────────────────
ranks = []
with io.open(CSV_PATH, encoding='utf-8-sig') as f:
    for i, r in enumerate(csv.DictReader(f)):
        ranks.append({'row': i, 'rank': int(r['순위']), 'name': r['관광지명'].strip(), 'count': int(r['검색건수']),
                      'mid': r['중분류 카테고리'], 'small': r['소분류 카테고리'], 'sgg': r['시/군/구']})
print(f'검색순위 {len(ranks)}행 · 파일 {os.path.basename(os.path.dirname(CSV_PATH))}')
print(f'  중분류 {dict(Counter(r["mid"] for r in ranks))} · 시군구 {dict(Counter(r["sgg"] for r in ranks))}')
dup = [n for n, c in Counter(r['name'] for r in ranks).items() if c > 1]
print(f'  같은 이름이 두 번 이상 나온 행: {dup or "없음"}')

catalog = {}
for it in kto('KorService2/areaBasedList2', f'&numOfRows=5000&pageNo=1&arrange=A&lDongRegnCd={REGN}&lDongSignguCd={LSIG}'):
    cid, title = str(it.get('contentid', '')).strip(), (it.get('title') or '').strip()
    try: x, y = float(it.get('mapx')), float(it.get('mapy'))
    except (TypeError, ValueError): continue
    c1 = (it.get('lclsSystm1') or '').strip()
    if not cid or not title or not c1 or not (33.0 <= y <= 38.7 and 124.5 <= x <= 132.0): continue   # KtoPlaceClient.toPlace
    catalog[cid] = {'name': title, 'c1': c1, 'c2': (it.get('lclsSystm2') or '').strip()}

probe = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
status = diagnose(probe, list(catalog))
targets = [pid for pid, p in catalog.items() if p['c1'] in ANNOUNCE and status.get(pid) == 'linked']
print(f'카탈로그 {len(catalog)} · 진단 기준일 {probe} · 예측 대상(이어짐, HS·NA·VE·LS·EX·EV) {len(targets)}'
      f' · 서버가 모르는 id {sum(v == "server_missing" for v in status.values())}')

# ── 매칭 (자바) ────────────────────────────────────────────────────────
paths = {k: os.path.join(WORK, f'{k}.tsv') for k in ('catalog', 'rank', 'forward', 'reverse')}
io.open(paths['catalog'], 'w', encoding='utf-8').write(''.join(f'{pid}\t{p["name"]}\n' for pid, p in catalog.items()))
io.open(paths['rank'], 'w', encoding='utf-8').write(''.join(f'{r["row"]}\t{r["name"]}\n' for r in ranks))
subprocess.run(['java', '-Dfile.encoding=UTF-8', '-cp', os.path.join(ROOT, 'backend/build/classes/java/main'),
                os.path.join(HERE, 'SearchRankMatch.java'), paths['catalog'], paths['rank'], paths['forward'], paths['reverse']],
               check=True)

def read_tsv(path):
    return [line.rstrip('\n').split('\t') for line in io.open(path, encoding='utf-8') if line.strip()]
forward = {int(row): (hit, [s for s in singles.split('|') if s]) for row, hit, singles in read_tsv(paths['forward'])}
reverse = {pid: (hit, [s for s in singles.split('|') if s]) for pid, hit, singles in read_tsv(paths['reverse'])}

ids_by_name = {}
for pid, p in catalog.items(): ids_by_name.setdefault(p['name'], []).append(pid)
target_set = set(targets)

# 서비스 방향(검색순위 이름 → 카탈로그)으로 이어진 장소
fwd_hits = {}                                   # pid → [검색순위 행]
for r in ranks:
    hit, _ = forward[r['row']]
    for pid in ids_by_name.get(hit, [])[:1]: fwd_hits.setdefault(pid, []).append(r)   # RegionCatalog.byName — 이름이 겹치면 먼저 온 것
dup_catalog = sorted({n for n, v in ids_by_name.items() if len(v) > 1 and any(p in target_set for p in v)})

# ── 실험 1 ─────────────────────────────────────────────────────────────
print('\n' + '=' * 100)
print('[실험 1] 매칭률 — 서비스 방향(검색순위 이름 → 서귀포 카탈로그, PlaceNameMatcher.match)')
matched = [p for p in targets if p in fwd_hits]
rev_matched = [p for p in targets if reverse[p][0]]
na = [p for p in targets if catalog[p]['c1'] == 'NA']
print(f'  (a) 예측 대상 {len(targets)}곳 중 이어짐 {len(matched)} → {pct(len(matched), len(targets))}')
print(f'      └ 자연(NA)만 분모로: {sum(p in fwd_hits for p in na)} / {len(na)} → {pct(sum(p in fwd_hits for p in na), len(na))}')
print(f'      └ 참고 — 반대 방향(카탈로그 이름 → 검색순위)으로 이어짐: {len(rev_matched)} → {pct(len(rev_matched), len(targets))}'
      f' · 둘 중 하나라도 {sum(p in fwd_hits or reverse[p][0] != "" for p in targets)}')
print(f'      └ 대분류별 (이어짐/대상): ' + ' · '.join(
    f'{c} {sum(p in fwd_hits for p in targets if catalog[p]["c1"] == c)}/{sum(catalog[p]["c1"] == c for p in targets)}'
    for c in sorted({catalog[p]['c1'] for p in targets})))
if dup_catalog: print(f'      ⚠️ 예측 대상 중 카탈로그에 같은 이름이 여럿인 곳: {dup_catalog}')
multi = {p: rs for p, rs in fwd_hits.items() if p in target_set and len(rs) > 1}
if multi: print(f'      ⚠️ 검색순위 여러 행이 한 장소에 이어짐: ' + '; '.join(f'{catalog[p]["name"]} ← {[r["name"] for r in rs]}' for p, rs in multi.items()))

print(f'\n  (b) 못 이은 예측 대상 {len(targets) - len(matched)}곳')
reasons = Counter(); rows_b = []
for p in targets:
    if p in fwd_hits: continue
    c = catalog[p]
    rev_hit, rev_singles = reverse[p]
    fwd_singles = sorted({r['name'] for r in ranks if c['name'] in forward[r['row']][1]})
    look = sorted(set(rev_singles) | set(fwd_singles))
    if len(look) >= 2: reason = '표기 차이 · 닮은 이름 여럿이라 매처가 보류'
    elif len(look) == 1: reason = '표기 차이 · 닮은 이름 하나인데 다른 장소와 겹쳐 보류' if not rev_hit else '반대 방향으로만 이어짐'
    elif c['c1'] != 'NA': reason = '데이터에 없음 · 자연관광 파일 밖 분류'
    else: reason = '데이터에 없음 · 자연 분류인데 닮은 이름 없음'
    reasons[reason] += 1; rows_b.append((reason, c['c1'], c['c2'], c['name'], look))
for k, v in reasons.most_common(): print(f'      {v:4d}  {k}')
for reason, c1, c2, name, look in sorted(rows_b):
    print(f'      - [{reason}] {c1}/{c2} {name}' + (f'  ↔ {look}' if look else ''))

print(f'\n  (c) 검색순위 {len(ranks)}행 중 예측 대상에 닿지 않은 행')
to_other = [r for r in ranks if forward[r['row']][0] and not any(p in target_set for p in ids_by_name[forward[r['row']][0]])]
to_none = [r for r in ranks if not forward[r['row']][0]]
print(f'      카탈로그의 예측 비대상 장소에 이어짐 {len(to_other)} · 카탈로그에 못 이음 {len(to_none)}'
      f' (그중 닮은 카탈로그 이름이 여럿이라 보류 {sum(len(forward[r["row"]][1]) >= 2 for r in to_none)})')
for r in to_other:
    ids = ids_by_name[forward[r['row']][0]]
    print(f'      - 비대상 {r["rank"]:3d}위 {r["name"]} → {forward[r["row"]][0]} ({catalog[ids[0]]["c1"]}/{catalog[ids[0]]["c2"]}, 진단 {status.get(ids[0])})')
for r in to_none:
    s = forward[r['row']][1]
    print(f'      - 못 이음 {r["rank"]:3d}위 {r["name"]} (검색 {r["count"]})' + (f'  ↔ {s}' if s else ''))

json.dump({'probe': probe, 'targets': targets, 'catalog': catalog, 'status': status,
           'fwd_hits': {p: [r['row'] for r in rs] for p, rs in fwd_hits.items()}, 'ranks': ranks},
          io.open(os.path.join(WORK, 'exp1.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print(f'\n실험 1 원자료 → {os.path.join(WORK, "exp1.json")}')
