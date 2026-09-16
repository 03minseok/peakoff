"""데이터랩 검색순위가 실제 방문 규모를 얼마나 반영하는가 — 스냅샷만으로, 추가 호출 없음 (2026-09-16).

무엇을 재나
  1. 지역 단위: 검색건수 합(전체 행 / 상위 20 평균 / 서비스에 이어진 행만) vs 공사 방문자 수(외지인+외국인 일평균)의 순위 상관. n=10.
  2. 장소 단위: 검색건수 vs 30일 창 집중률(최댓값·평균). 지역 안 검색 5분위별 max 집중률 중앙값.
  3. 등급 검증: 대형/중형/소형/미상별로 검색과 무관한 대리값(연관 관광지 등장 빈도)의 분포. 미상 313곳이 어느 쪽에 가까운지.

자료
  - 검색순위 CSV: ~/Downloads/<scale-grades.json csv_file>/…검색순위.csv (지역별 500행, 12개월 합)
  - 방문자 수: analysis/region-scale/visitors_20250816_20260815.csv (시군구×일, 외지인+외국인)
  - 집중률·카탈로그·연관·진단: analysis/place-scale/b2-runs/20260914_234313/snapshots/<slug>/ (창 2026-09-14~10-13)
  - 검색행→장소 연결: 같은 실행의 link_audit_<slug>.csv (서비스 PlaceNameMatcher 결과)
  - 등급: backend/src/main/resources/scale-grades.json

⚠️ 연관 빈도의 이름 매칭은 파이썬 근사(공백·괄호 제거 완전일치 → 유일 포함)다. 코드는 바꾸지 않는다.
"""
import csv, glob, io, json, os, random, re, statistics as st, sys
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
RUN = os.path.join(ROOT, 'analysis', 'place-scale', 'b2-runs', '20260914_234313')
GRADES = json.load(io.open(os.path.join(ROOT, 'backend/src/main/resources/scale-grades.json'), encoding='utf-8'))
SLUGS = list(GRADES['regions'].keys())  # 여수 없음(집중률 자료 없음)
SGG = {'gyeongju': '47130', 'jeju': '50110', 'seogwipo': '50130', 'sokcho': '51210', 'taean': '44825',
       'chuncheon': '51110', 'gapyeong': '41820', 'chungju': '43130', 'tongyeong': '48220', 'namwon': '52190'}
LABEL = {'gyeongju': '경주', 'jeju': '제주시', 'seogwipo': '서귀포', 'sokcho': '속초', 'taean': '태안',
         'chuncheon': '춘천', 'gapyeong': '가평', 'chungju': '충주', 'tongyeong': '통영', 'namwon': '남원'}

# ---------- 통계 도우미 (외부 패키지 없이)
def rank(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs); i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]: j += 1
        for k in range(i, j + 1): r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r
def pearson(x, y):
    mx, my = st.mean(x), st.mean(y)
    sx = sum((a - mx) ** 2 for a in x) ** .5; sy = sum((b - my) ** 2 for b in y) ** .5
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy) if sx and sy else float('nan')
def spearman(x, y): return pearson(rank(x), rank(y))
def kendall(x, y):
    c = d = 0
    for i in range(len(x)):
        for j in range(i + 1, len(x)):
            s = (x[i] - x[j]) * (y[i] - y[j])
            c += s > 0; d += s < 0
    return (c - d) / (c + d) if c + d else float('nan')
def perm_p(x, y, stat, n=20000, seed=20260916):
    rnd = random.Random(seed); obs = abs(stat(x, y)); y2 = list(y); hit = 0
    for _ in range(n):
        rnd.shuffle(y2); hit += abs(stat(x, y2)) >= obs - 1e-12
    return hit / n
def median(xs): return st.median(xs) if xs else float('nan')
def pct(a, b): return f'{100 * a / b:.1f}%' if b else '—'

# ---------- 자료 읽기
def read_search_csv(slug):
    folder = GRADES['regions'][slug]['csv_file']
    paths = glob.glob(os.path.expanduser(f'~/Downloads/{folder}/*검색순위.csv'))
    assert paths, folder
    with io.open(paths[0], encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    return [{'rank': int(r['순위']), 'name': r['관광지명'], 'mid': r['중분류 카테고리'], 'count': int(r['검색건수'])} for r in rows]

def read_link_audit(slug):
    with io.open(os.path.join(RUN, f'link_audit_{slug}.csv'), encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def read_snapshot(slug, name):
    return json.load(io.open(os.path.join(RUN, 'snapshots', slug, name), encoding='utf-8'))

def visitors_daily_mean():
    by = defaultdict(list)
    with io.open(os.path.join(ROOT, 'analysis/region-scale/visitors_20250816_20260815.csv'), encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            by[r['region']].append(float(r['nonlocal_plus_foreign']))
    return {k: st.mean(v) for k, v in by.items()}

def norm(name):
    s = re.sub(r'\[.*?\]|\(.*?\)', '', name)
    return re.sub(r'\s+|·|/', '', s).lower()

out = []
def P(*a): line = ' '.join(str(x) for x in a); print(line); out.append(line)

# =====================================================================
P('# 검색순위(데이터랩) 타당성 실측 — 방문 규모를 얼마나 반영하나 (2026-09-16, 추가 호출 없음)')
P('')
visitors = visitors_daily_mean()

# ---------- 1. 지역 단위
P('## 1. 지역 단위 — 검색건수 vs 공사 방문자 수 (n = 10, 여수 제외)')
rows = []
for slug in SLUGS:
    srch = read_search_csv(slug); audit = read_link_audit(slug)
    linked = [int(r['search_count']) for r in audit if r['place_id'] and r['forecast_status'] == 'linked']
    rows.append({'slug': slug, 'visitors': visitors[slug], 'total': sum(r['count'] for r in srch),
                 'top20': st.mean(r['count'] for r in srch[:20]), 'top50': sum(r['count'] for r in srch[:50]),
                 'linked': sum(linked), 'linked_n': len(linked), 'rows': len(srch),
                 'period': GRADES['regions'][slug]['period']})
P('')
P('| 지역 | 방문자 일평균(외지인+외국인) | 검색 합(500행) | 상위20 평균 | 서비스에 이어진 행 합(n) | 검색 기준기간 |')
P('|---|--:|--:|--:|--:|---|')
for r in sorted(rows, key=lambda r: -r['visitors']):
    P(f"| {LABEL[r['slug']]} | {r['visitors']:,.0f} | {r['total']:,} | {r['top20']:,.0f} | {r['linked']:,} ({r['linked_n']}) | {r['period']} |")
P('')
P('| 검색 지표 | 스피어만 ρ | 켄달 τ | 순열검정 p(ρ, 2만 회) |')
P('|---|--:|--:|--:|')
v = [r['visitors'] for r in rows]
for key, label in [('total', '전체 500행 합'), ('top20', '상위 20곳 평균'), ('top50', '상위 50곳 합'), ('linked', '서비스에 이어진 행 합')]:
    x = [r[key] for r in rows]
    P(f'| {label} | {spearman(x, v):+.2f} | {kendall(x, v):+.2f} | {perm_p(x, v, spearman):.3f} |')
P('')
P('⚠️ 지역이 10곳뿐이라 상관계수의 신뢰구간이 넓다(ρ 0.6이어도 p≈0.07 수준). 방향과 크기만 읽고 유의성은 약하게 본다.')
P('⚠️ 방문자 수는 2025-08-16~2026-08-15 일평균, 검색은 지역마다 12개월 합(기준기간이 둘로 갈린다). 둘 다 순위로만 견줬다.')
P('')

# ---------- 2. 장소 단위: 검색건수 vs 집중률
P('## 2. 장소 단위 — 검색건수 vs 30일 창 집중률 (창 2026-09-14~10-13)')
P('')
pooled = []   # (slug, pid, count, pct_in_region, max_c, mean_c, p90_c)
per_region = []
for slug in SLUGS:
    audit = read_link_audit(slug); diag = read_snapshot(slug, 'diagnosis.json')['quiet']
    # 한 장소에 여러 검색 행이 붙으면 최댓값(본체 행) — build_scale_grades와 같은 규칙. 부속 시설 행은 used_for_grade=False라 뺀다.
    best = {}
    for r in audit:
        if r['place_id'] and r['used_for_grade'] == 'True' and r['place_id'] in diag:
            best[r['place_id']] = max(best.get(r['place_id'], 0), int(r['search_count']))
    counts = sorted(best.values())
    items = []
    for pid, cnt in best.items():
        q = [v for v in diag[pid].values() if isinstance(v, int)]
        if not q: continue
        c = [100 - x for x in q]
        p = sum(1 for x in counts if x <= cnt) / len(counts)
        items.append((slug, pid, cnt, p, max(c), st.mean(c), sorted(c)[int(0.9 * (len(c) - 1))]))
    pooled += items; per_region.append((slug, items))
P('| 지역 | 장소 n | ρ(검색, max 집중률) | ρ(검색, 평균 집중률) | ρ(검색, p90 집중률) |')
P('|---|--:|--:|--:|--:|')
for slug, items in per_region:
    x = [i[2] for i in items]
    P(f'| {LABEL[slug]} | {len(items)} | {spearman(x, [i[4] for i in items]):+.2f} | {spearman(x, [i[5] for i in items]):+.2f} | {spearman(x, [i[6] for i in items]):+.2f} |')
x = [i[3] for i in pooled]
P(f'| **합계(지역 안 백분위)** | {len(pooled)} | {spearman(x, [i[4] for i in pooled]):+.2f} | {spearman(x, [i[5] for i in pooled]):+.2f} | {spearman(x, [i[6] for i in pooled]):+.2f} |')
P('')
P('### 지역 안 검색 5분위별 집중률 (합계)')
P('')
P('| 검색 5분위 | 장소 n | max 집중률 중앙 | 평균 집중률 중앙 | 창 안 최성수기(max ≥ 90) 비율 | 30일 평균 붐빔(≥ 65) 비율 |')
P('|---|--:|--:|--:|--:|--:|')
for lo, hi, name in [(0.8, 1.01, '상위 20% (대형 자리)'), (0.6, 0.8, '60~80%'), (0.4, 0.6, '40~60%'), (0.2, 0.4, '20~40%'), (0, 0.2, '하위 20%')]:
    g = [i for i in pooled if lo < i[3] <= hi] if lo else [i for i in pooled if i[3] <= hi]
    if not g: continue
    P(f'| {name} | {len(g)} | {median([i[4] for i in g]):.0f} | {median([i[5] for i in g]):.0f} | {pct(sum(1 for i in g if i[4] >= 90), len(g))} | {pct(sum(1 for i in g if i[5] >= 65), len(g))} |')
P('')
P('⚠️ 집중률은 관광지마다 자기 최성수기를 100으로 둔 상대값이라, "검색이 많은 곳의 max가 높다"는 "창 안에 자기 성수기가 든다"이지 사람이 많다가 아니다.')
P('')

# ---------- 3. 등급별 검증 — 검색과 무관한 대리값(연관 관광지 등장 빈도)
P('## 3. 규모 등급별 — 검색과 무관한 대리값(연관 관광지 등장 빈도)과의 방향')
P('')
P('연관 관광지 API(`TarRlteTarService1`, 기준월 202504)에서 **같은 시군구 안** 연관 목록에 그 장소가 등장한 횟수. 이름 매칭은 파이썬 근사.')
P('')
grade_rows = []; unknown_rows = []
P('| 지역 | 대형 n · 빈도 중앙 · 등장률 | 중형 | 소형 | **미상** | 미상/진단 가능 |')
P('|---|---|---|---|---|--:|')
tot = defaultdict(list)
for slug in SLUGS:
    catalog = read_snapshot(slug, 'catalog_items.json'); related = read_snapshot(slug, 'related_items.json')
    diag = read_snapshot(slug, 'diagnosis.json')['quiet']; grades = GRADES['regions'][slug]['grades']
    by_norm = defaultdict(list)
    for c in catalog: by_norm[norm(c['title'])].append(c['contentid'])
    freq = defaultdict(int); unmatched = 0
    for r in related:
        if r.get('rlteSignguCd') != SGG[slug]: continue
        key = norm(r['rlteTatsNm']); ids = by_norm.get(key)
        if not ids:
            cands = [v for k, v in by_norm.items() if key and (key in k or k in key) and len(k) >= 2]
            ids = cands[0] if len(cands) == 1 else None
        if ids and len(ids) == 1: freq[ids[0]] += 1
        else: unmatched += 1
    groups = {3: [], 2: [], 1: [], 0: []}
    names = {c['contentid']: c['title'] for c in catalog}
    for pid in diag:
        groups[grades.get(pid, 0)].append(freq.get(pid, 0))
        if grades.get(pid, 0) == 0 and freq.get(pid, 0) >= 5:
            unknown_rows.append((freq[pid], LABEL[slug], names.get(pid, pid), pid))
    def cell(g): return f'{len(g)} · {median(g):.0f} · {pct(sum(1 for f in g if f > 0), len(g))}' if g else '—'
    P(f'| {LABEL[slug]} | {cell(groups[3])} | {cell(groups[2])} | {cell(groups[1])} | {cell(groups[0])} | {pct(len(groups[0]), len(diag))} |')
    for k in groups: tot[k] += groups[k]
def cell(g): return f'{len(g)} · 중앙 {median(g):.0f} · 평균 {st.mean(g):.1f} · 등장률 {pct(sum(1 for f in g if f > 0), len(g))}' if g else '—'
P('')
P('| 합계 | 대형 | 중형 | 소형 | 미상 |')
P('|---|---|---|---|---|')
P(f'| 연관 등장 빈도 (n · 중앙 · 평균 · 등장률) | {cell(tot[3])} | {cell(tot[2])} | {cell(tot[1])} | {cell(tot[0])} |')
# 등급 vs 빈도 순위상관 (등급 있는 곳만)
xs, ys = [], []
for k in (3, 2, 1):
    xs += [k] * len(tot[k]); ys += tot[k]
P('')
P(f'등급(3/2/1) vs 연관 빈도 스피어만 ρ = {spearman(xs, ys):+.2f} (n={len(xs)}) · 켄달 τ = {kendall(xs, ys):+.2f}')
# 미상이 어느 등급과 닮았나: 빈도 분포의 사분위
def q(g):
    s = sorted(g); n = len(s)
    return f'p25 {s[n // 4]} · 중앙 {s[n // 2]} · p75 {s[3 * n // 4]} · 0인 비율 {pct(sum(1 for f in g if f == 0), n)}' if n else '—'
P('')
P('| 분위 | 대형 | 중형 | 소형 | 미상 |')
P('|---|---|---|---|---|')
P(f'| 연관 빈도 | {q(tot[3])} | {q(tot[2])} | {q(tot[1])} | {q(tot[0])} |')
P('')
P('### 미상인데 연관 빈도가 5 이상인 곳 — 등급표의 이름 구멍 후보')
P('')
P('| 연관 빈도 | 지역 | 장소 (contentid) |')
P('|--:|---|---|')
for f, region, name, pid in sorted(unknown_rows, reverse=True)[:25]:
    P(f'| {f} | {region} | {name} ({pid}) |')
P('')
P(f'미상 {len(tot[0])}곳 중 연관 빈도 5 이상 {len(unknown_rows)}곳, 1 이상 {sum(1 for f in tot[0] if f > 0)}곳.')
P('')

io.open(os.path.join(os.path.dirname(__file__), 'search-rank-results', 'VALIDITY_20260916.md'), 'w', encoding='utf-8').write('\n'.join(out) + '\n')
