# -*- coding: utf-8 -*-
"""규모 문(관문 8) — 원래 장소보다 큰 곳을 후보에서 빼면 무엇이 남나.

PLACE OFF 점수식(한적도 70 + 근접도 30)은 그대로 두고 문 하나를 더하는 안을 잰다.

    규모등급(후보) ≤ 규모등급(원래 장소)

규모등급은 이미 부르는 두 API로 거칠게 세 단계로 나눈다.
    대형  중심 관광지 30위 안  또는  연관 목록(관광지 유형) 등장 빈도가 지역 상위 1/3
    중형  중심 관광지 100위 안  또는  연관 목록에 한 번이라도 등장  또는  연관 목록의 기준 장소
    소형  어느 신호도 없음 (= 미상)

재는 것
    1. 커버리지   신호가 하나라도 있는 장소 비율 (hubRank 단독은 후보 쌍의 13%였다)
    2. 문 전후    붐빔 칸마다 후보가 남는가 · 3곳을 채우는가 · 역방향 비율
                  G0 문 없음(지금) · G1 미상=소형으로 양쪽 적용 · G2 미상 후보는 제외, 미상 원래 장소엔 문 없음
    3. 기준선     개선폭(+5) 조건 없이 같은 분류·15km 후보를 볼 때의 역방향 비율

⚠️ 역방향은 hubRank로 잰다. 문도 hubRank를 쓰므로 문 적용 뒤의 감소는 일부 순환이다 —
   독립 검증이 아니라 "문이 설계대로 도는가"와 "후보가 얼마나 남는가"의 확인이다.
⚠️ 검증용이다. 서비스는 이 파일을 읽지 않는다. 이름 매칭·후보 재현은 measure.py와 같은 근사다.

실행: python analysis/place-scale/gate.py   (공사 API 12회 호출 · application-local.yml의 키 사용)
"""
import io, json, math, os, re, sys, urllib.request
from collections import Counter

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
KEY = re.search(r'service-key:\s*"([^"]+)"',
    io.open(os.path.join(ROOT, 'backend/src/main/resources/application-local.yml'), encoding='utf-8').read()).group(1)
B = 'https://apis.data.go.kr/B551011'
COMMON = f'?serviceKey={KEY}&MobileOS=ETC&MobileApp=PEAKOFF&_type=json'

REGIONS = {'경주': ('47', '47130', '47', '130', '경주'),
           '제주시': ('50', '50110', '50', '110', '제주'),
           '서귀포': ('50', '50130', '50', '130', '서귀포')}

# 서버 상수 — measure.py와 같다
MIN_GAIN = 5; MAX_KM = 15.0; PENALTY_PER_KM = 5.0; W_Q = 0.7; W_P = 0.3
CROWDED_BELOW = 35; POOL = 3
# 규모 문 — 이 측정이 제안하는 값
HUB_LARGE = 30          # 중심 관광지 이 순위 안이면 대형
FREQ_LARGE_FLOOR = 2    # 등장 빈도 상위 1/3 경계가 1로 떨어지면 "한 번 나온 곳 = 대형"이 되므로 바닥을 둔다

SMALL, MID, LARGE = 0, 1, 2
TIER_NAME = {SMALL: '소형(미상)', MID: '중형', LARGE: '대형'}
GATES = ('G0', 'G1', 'G2')
GATE_NAME = {'G0': '문 없음(지금)', 'G1': '미상=소형', 'G2': '미상 후보 제외'}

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
    for w in (word + '시', word):
        if s.startswith(w) and len(s) - len(w) >= 2: return s[len(w):]
    return s

def km(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0]); dl = math.radians(b[1] - a[1])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))

def rec(q, d): return round(W_Q * q + W_P * max(0.0, min(100.0, 100.0 - d * PENALTY_PER_KM)))
def pct(n, d): return f'{100 * n / d:5.1f}%' if d else '   - '

def new_stats(): return {'slots': 0, 'any': 0, 'three': 0, 'shown': 0, 'unknown': 0, 'tier_rev': 0, 'known': 0, 'rev': 0}

def add(total, part):
    for k, v in part.items(): total[k] += v

def report(stats, indent='    '):
    for g in GATES:
        s = stats[g]
        print(f'{indent}{g} {GATE_NAME[g]:10s}  후보 남음 {pct(s["any"], s["slots"])} · 3곳 채움 {pct(s["three"], s["slots"])}'
              f' · 규모 역전 {pct(s["tier_rev"], s["shown"])} · hubRank 역방향 {pct(s["rev"], s["known"])} ({s["known"]}쌍)'
              f' · 보여줄 후보 중 미상 {pct(s["unknown"], s["shown"])}')

totals = {g: new_stats() for g in GATES}
base_total = {'known': 0, 'rev': 0}

for label, (area, signgu, regn, lsig, word) in REGIONS.items():
    cat = {}
    for it in call('KorService2/areaBasedList2', f'&numOfRows=5000&pageNo=1&arrange=A&lDongRegnCd={regn}&lDongSignguCd={lsig}'):
        try: x, y = float(it.get('mapx') or 0), float(it.get('mapy') or 0)
        except ValueError: continue
        if not (33.0 <= y <= 38.7 and 124.5 <= x <= 132.0) or not it.get('lclsSystm1'): continue
        cat.setdefault(norm(it['title'], word),
                       {'name': it['title'], 'xy': (y, x), 'c1': it['lclsSystm1'], 'c2': it.get('lclsSystm2', '')})
    cn = {}
    for it in call('TatsCnctrRateService/tatsCnctrRatedList', f'&numOfRows=10000&pageNo=1&areaCd={area}&signguCd={signgu}'):
        cn.setdefault(norm(it['tAtsNm'], word), {})[str(it['baseYmd']).strip()] = float(it['cnctrRate'])

    rel, freq_sets, bases, raw = {}, {}, set(), {}
    for it in call('TarRlteTarService1/areaBasedList1', f'&numOfRows=20000&pageNo=1&baseYm=202504&areaCd={area}&signguCd={signgu}'):
        if str(it.get('rlteSignguCd', '')).strip() != signgu: continue
        b, r = norm(it['tAtsNm'], word), norm(it['rlteTatsNm'], word)
        bases.add(b); raw.setdefault(r, it['rlteTatsNm'])
        rel.setdefault(b, set()).add(r)                      # 출처 판정은 서버처럼 유형을 가리지 않는다
        if it.get('rlteCtgryLclsNm') == '관광지':             # 규모 신호는 관광지 유형만 센다
            freq_sets.setdefault(r, set()).add(b)
    freq = {k: len(v) for k, v in freq_sets.items()}

    hub, hub_raw = {}, []
    for it in call('LocgoHubTarService1/areaBasedList1', f'&numOfRows=500&pageNo=1&baseYm=202504&areaCd={area}&signguCd={signgu}'):
        k = norm(it.get('hubTatsNm', ''), word); r = int(it.get('hubRank') or 0) or None
        if not r: continue
        hub_raw.append((r, it.get('hubTatsNm', ''), k))
        if k not in hub or r < hub[k]: hub[k] = r

    uni = {k: cat[k] for k in cat if k in cn}
    keys = list(uni)
    present = sorted(freq[k] for k in keys if freq.get(k, 0) >= 1)
    freq_large = max(present[int(len(present) * 2 / 3)] if present else math.inf, FREQ_LARGE_FLOOR)

    def known(k): return k in hub or freq.get(k, 0) >= 1 or k in bases
    def tier(k):
        r, f = hub.get(k), freq.get(k, 0)
        if (r is not None and r <= HUB_LARGE) or f >= freq_large: return LARGE
        return MID if known(k) else SMALL

    near = {o: [c for c in keys if c != o and compatible(uni[o], uni[c]) and km(uni[o]['xy'], uni[c]['xy']) <= MAX_KM]
            for o in keys}
    dates = sorted({d for k in keys for d in cn[k]})

    stats = {g: new_stats() for g in GATES}
    base = {'known': 0, 'rev': 0}
    crowded = set()
    for date in dates:
        for o in keys:
            if date not in cn[o]: continue
            oq = round(100 - cn[o][date])
            if oq >= CROWDED_BELOW: continue
            crowded.add(o)
            cands = []
            for c in near[o]:
                if date not in cn[c]: continue
                cq = round(100 - cn[c][date])
                if o in hub and c in hub:                    # 기준선: 개선폭 조건 없이
                    base['known'] += 1; base['rev'] += hub[c] < hub[o]
                if cq - oq < MIN_GAIN: continue
                cands.append(('연관' if c in rel.get(o, ()) else '지역', rec(cq, km(uni[o]['xy'], uni[c]['xy'])), c))

            to, origin_known = tier(o), known(o)
            allow = {'G0': lambda c: True,
                     'G1': lambda c: tier(c) <= to,
                     'G2': lambda c: known(c) and (not origin_known or tier(c) <= to)}
            for g in GATES:
                kept = [x for x in cands if allow[g](x[2])]
                by = {'연관': [], '지역': []}
                for src, score, c in kept: by[src].append((score, c))
                shown = [c for src in by for _, c in sorted(by[src], reverse=True)[:POOL]]
                s = stats[g]
                s['slots'] += 1; s['any'] += bool(shown); s['three'] += len(kept) >= 3
                for c in shown:
                    s['shown'] += 1; s['unknown'] += not known(c); s['tier_rev'] += tier(c) > to
                    if o in hub and c in hub:
                        s['known'] += 1; s['rev'] += hub[c] < hub[o]

    print('=' * 100)
    print(f'[{label}]  예측 창 {dates[0]}~{dates[-1]} · 진단 가능 장소 {len(keys)}곳 · 붐빔 판정 장소 {len(crowded)}곳')
    print(f'  규모 신호  중심 관광지 {pct(sum(k in hub for k in keys), len(keys))}'
          f' · 연관 등장 {pct(sum(freq.get(k, 0) >= 1 for k in keys), len(keys))}'
          f' · 기준 장소 {pct(sum(k in bases for k in keys), len(keys))}'
          f'  → 하나라도 {pct(sum(known(k) for k in keys), len(keys))}'
          f'  (붐빔 판정 장소 {pct(sum(known(k) for k in crowded), len(crowded))})')
    tiers = Counter(tier(k) for k in keys)
    print(f'  등급 분포  ' + ' · '.join(f'{TIER_NAME[t]} {tiers[t]}' for t in (LARGE, MID, SMALL))
          + f'   (대형 경계: 중심 {HUB_LARGE}위 안 또는 등장 빈도 ≥ {freq_large})')
    lost_hub = [f'{r}.{name}' for r, name, k in sorted(hub_raw) if r <= HUB_LARGE and k not in uni]
    print(f'  중심 30위 중 진단 가능 장소에 안 닿은 이름 {len(lost_hub)}개: ' + ', '.join(lost_hub[:15]))
    lost_rel = sorted(((f, raw[k]) for k, f in freq.items() if f >= freq_large and k not in uni), reverse=True)
    print(f'  연관 대형 중 안 닿은 이름 {len(lost_rel)}개: ' + ', '.join(f'{n}({f})' for f, n in lost_rel[:15]))
    print(f'  기준선 hubRank 역방향 (개선폭 조건 없음) {pct(base["rev"], base["known"])} ({base["known"]}쌍)')
    report(stats)
    for g in GATES: add(totals[g], stats[g])
    add(base_total, base)

print('=' * 100)
print('[세 지역 합계]')
print(f'  기준선 hubRank 역방향 (개선폭 조건 없음) {pct(base_total["rev"], base_total["known"])} ({base_total["known"]}쌍)')
report(totals, '  ')
