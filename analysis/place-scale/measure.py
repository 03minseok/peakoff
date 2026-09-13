# -*- coding: utf-8 -*-
"""PLACE OFF가 사람을 더 유명한 곳으로 보내고 있지는 않은가 — 중심 관광지 순위(hubRank)로 잰다.

집중률이 "관광지마다 자기 최성수기를 100으로 둔 상대값"이라면, 한적도가 5점 높은 후보가
실제로는 사람이 더 많이 가는 곳일 수 있다. 인원을 직접 잴 자료는 없으므로
중심 관광지 순위(hubRank, 작을수록 유명)를 인기의 대리값으로 쓴다.

  (a) 역방향 비율   붐빔(한적도<35) 판정을 받은 (장소, 날짜)마다 PLACE OFF 후보를 재현하고,
                    후보의 hubRank가 원래 장소보다 작은(= 더 유명한) 비율
  (b) 출처 편향     연관 관광지 / 지역 카탈로그 후보의 비율과 hubRank 분포
  (c) 순위 미상     중심 관광지 목록(지역당 최대 500곳)에 없는 장소의 비율

판정 기준: (a) 10% 미만이면 문구 수정으로 충분 · 30% 초과면 가드가 필요.

⚠️ 검증용이다. 서비스는 이 파일을 읽지 않는다.
⚠️ 서버 재현은 근사다. 거르기(자기 자신·분류 호환·15km·그날 자료·+5점)와 점수식은 서버와 같지만,
   이름 매칭은 PlaceNameMatcher 대신 "괄호 제거 + 공백 제거 + 지역어 떼기" 완전 일치로 흉내 낸다.
   "보여줄 수 있는 후보"는 출처별 추천도 상위 3곳의 합집합이다(reserveOne · POOL_SIZE=3).
   코스 중복 제외(exclude)는 재현하지 않는다.

실행: python analysis/place-scale/measure.py   (공사 API 12회 호출 · application-local.yml의 키 사용)
"""
import io, json, math, os, re, statistics as st, sys, urllib.request

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
KEY = re.search(r'service-key:\s*"([^"]+)"',
    io.open(os.path.join(ROOT, 'backend/src/main/resources/application-local.yml'), encoding='utf-8').read()).group(1)
B = 'https://apis.data.go.kr/B551011'
COMMON = f'?serviceKey={KEY}&MobileOS=ETC&MobileApp=PEAKOFF&_type=json'

# 라벨: (집중률 areaCd, signguCd, 관광정보 lDongRegnCd, lDongSignguCd, 떼어낼 지역어)
REGIONS = {'경주': ('47', '47130', '47', '130', '경주'),
           '제주시': ('50', '50110', '50', '110', '제주'),
           '서귀포': ('50', '50130', '50', '130', '서귀포')}

# 서버 상수 — AlternativeStandard · RecommendationScorer · ScoreWeights · CongestionLevel · WeightedPicker
MIN_GAIN = 5; MAX_KM = 15.0; PENALTY_PER_KM = 5.0; W_Q = 0.7; W_P = 0.3
CROWDED_BELOW = 35; POOL = 3

# PlaceCategories.compatible 그대로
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

def call(path, q):
    body = json.loads(urllib.request.urlopen(f'{B}/{path}{COMMON}{q}', timeout=90).read().decode('utf-8'))['response']['body']
    it = (body.get('items') or {}); it = it.get('item') if isinstance(it, dict) else None
    return it or []

def norm(s, word):
    s = re.sub(r'\s+', '', re.sub(r'[\[\(].*?[\]\)]', '', s or '')).lower()
    for w in (word + '시', word):          # 긴 것부터 — "서귀포시…"에서 "서귀포"만 떼면 "시…"가 남는다
        if s.startswith(w) and len(s) - len(w) >= 2: return s[len(w):]
    return s

def km(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0]); dl = math.radians(b[1] - a[1])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))

def rec(q, d): return round(W_Q * q + W_P * max(0.0, min(100.0, 100.0 - d * PENALTY_PER_KM)))
def pct(n, d): return f'{100 * n / d:5.1f}%' if d else '   - '
def dist(ranks):
    known = sorted(r for r in ranks if r is not None)
    if not known: return '순위 아는 후보 없음'
    q = lambda f: known[min(len(known) - 1, int(len(known) * f))]
    return (f'p25 {q(.25):3d} · 중앙 {st.median(known):5.1f} · p75 {q(.75):3d}'
            f' · 50위 안 {pct(sum(r <= 50 for r in known), len(known))}'
            f' · 미상 {pct(sum(r is None for r in ranks), len(ranks))}')

def empty():
    return {'pairs': 0, 'known': 0, 'rev': 0, 'rev_unknown_last': 0, 'ranks': {'연관': [], '지역': []}}

def tally(t, origin_rank, cands):
    for src, rank in cands:
        t['pairs'] += 1; t['ranks'][src].append(rank)
        # 미상 = 목록 500곳 밖 = 최하위로 두는 가정(민감도 확인용)
        o = origin_rank if origin_rank is not None else math.inf
        c = rank if rank is not None else math.inf
        if c < o: t['rev_unknown_last'] += 1
        if origin_rank is not None and rank is not None:
            t['known'] += 1
            if rank < origin_rank: t['rev'] += 1

def report(label, t):
    rel, reg = len(t['ranks']['연관']), len(t['ranks']['지역'])
    print(f'    후보 {t["pairs"]:6d}쌍 (연관 {pct(rel, t["pairs"])} · 지역 {pct(reg, t["pairs"])})')
    print(f'    (a) 역방향 {pct(t["rev"], t["known"])}  ← 둘 다 순위를 아는 {t["known"]}쌍 기준')
    print(f'        역방향 {pct(t["rev_unknown_last"], t["pairs"])}  ← 미상을 최하위로 둔 가정, 전체 쌍 기준')
    print(f'    (b) 연관 hubRank  {dist(t["ranks"]["연관"])}')
    print(f'        지역 hubRank  {dist(t["ranks"]["지역"])}')

totals = {'eligible': empty(), 'showable': empty()}
for label, (area, signgu, regn, lsig, word) in REGIONS.items():
    cat = {}
    for it in call('KorService2/areaBasedList2', f'&numOfRows=5000&pageNo=1&arrange=A&lDongRegnCd={regn}&lDongSignguCd={lsig}'):
        try: x, y = float(it.get('mapx') or 0), float(it.get('mapy') or 0)
        except ValueError: continue
        if not (33.0 <= y <= 38.7 and 124.5 <= x <= 132.0) or not it.get('lclsSystm1'): continue   # KtoPlaceClient.toPlace
        cat.setdefault(norm(it['title'], word),
                       {'name': it['title'], 'xy': (y, x), 'c1': it['lclsSystm1'], 'c2': it.get('lclsSystm2', '')})
    cn = {}
    for it in call('TatsCnctrRateService/tatsCnctrRatedList', f'&numOfRows=10000&pageNo=1&areaCd={area}&signguCd={signgu}'):
        cn.setdefault(norm(it['tAtsNm'], word), {})[str(it['baseYmd']).strip()] = float(it['cnctrRate'])
    rel = {}
    for it in call('TarRlteTarService1/areaBasedList1', f'&numOfRows=20000&pageNo=1&baseYm=202504&areaCd={area}&signguCd={signgu}'):
        if str(it.get('rlteSignguCd', '')).strip() != signgu: continue
        rel.setdefault(norm(it['tAtsNm'], word), set()).add(norm(it['rlteTatsNm'], word))
    hub = {}
    hub_items = call('LocgoHubTarService1/areaBasedList1', f'&numOfRows=500&pageNo=1&baseYm=202504&areaCd={area}&signguCd={signgu}')
    for it in hub_items:
        k = norm(it.get('hubTatsNm', ''), word); r = int(it.get('hubRank') or 0) or None
        if r and (k not in hub or r < hub[k]): hub[k] = r

    uni = {k: cat[k] for k in cat if k in cn}              # 진단 가능한 장소 = 카탈로그 ∩ 집중률
    keys = list(uni)
    near = {o: [c for c in keys if c != o and compatible(uni[o], uni[c]) and km(uni[o]['xy'], uni[c]['xy']) <= MAX_KM]
            for o in keys}
    dates = sorted({d for k in keys for d in cn[k]})

    t = {'eligible': empty(), 'showable': empty()}
    crowded_slots = crowded_places = 0; seen = set()
    for date in dates:
        for o in keys:
            if date not in cn[o]: continue
            oq = round(100 - cn[o][date])
            if oq >= CROWDED_BELOW: continue
            crowded_slots += 1; seen.add(o)
            by_src = {'연관': [], '지역': []}
            for c in near[o]:
                if date not in cn[c]: continue
                cq = round(100 - cn[c][date])
                if cq - oq < MIN_GAIN: continue
                src = '연관' if c in rel.get(o, ()) else '지역'
                by_src[src].append((rec(cq, km(uni[o]['xy'], uni[c]['xy'])), c))
            eligible = [(s, hub.get(c)) for s in by_src for _, c in by_src[s]]
            showable = [(s, hub.get(c)) for s in by_src for _, c in sorted(by_src[s], reverse=True)[:POOL]]
            for kind, cands in (('eligible', eligible), ('showable', showable)):
                tally(t[kind], hub.get(o), cands); tally(totals[kind], hub.get(o), cands)

    print('=' * 84)
    print(f'[{label}]  예측 창 {dates[0]}~{dates[-1]} ({len(dates)}일)')
    print(f'  카탈로그 {len(cat)}곳 · 집중률 {len(cn)}곳 · 매칭 {len(uni)}곳 · 중심 관광지 목록 {len(hub_items)}곳')
    # 미상이 "순위 밖"인지 "이름을 못 이어서"인지 가른다 — 목록 이름이 우리 쪽 어디까지 닿는가
    print(f'  중심 관광지 이름 {len(hub)}개 → 카탈로그에 닿음 {sum(k in cat for k in hub)}'
          f' · 집중률에 닿음 {sum(k in cn for k in hub)} · 진단 가능 장소에 닿음 {sum(k in uni for k in hub)}')
    print(f'  (c) 순위 미상: 매칭된 장소 {pct(sum(k not in hub for k in keys), len(keys))}'
          f' · 붐빔 판정 장소 {pct(sum(k not in hub for k in seen), len(seen))} ({len(seen)}곳)')
    print(f'  붐빔 판정 (장소×날짜) {crowded_slots}칸')
    print('  ── 자격을 통과한 후보 전부'); report(label, t['eligible'])
    print('  ── 보여줄 수 있는 후보 (출처별 상위 3)'); report(label, t['showable'])

print('=' * 84)
print('[세 지역 합계]')
print('  ── 자격을 통과한 후보 전부'); report('합계', totals['eligible'])
print('  ── 보여줄 수 있는 후보 (출처별 상위 3)'); report('합계', totals['showable'])
