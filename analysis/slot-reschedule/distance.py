# -*- coding: utf-8 -*-
"""기간 안 날짜 재배치 제안이 동선을 얼마나 바꾸는가.

⚠️ 검증용. 공사 추가 호출 없음. 코드 변경 없음.

■ 자료 (둘 다 2026-09-14, 같은 실행의 캐시)
  · 날짜별 한적도: analysis/place-scale/b2-runs/20260914_234313/snapshots/<지역>/diagnosis.json
      — 서버 진단 API가 **이름 매칭까지 끝낸** 장소 ID → 날짜 → 한적도. 창 9/14~10/13(30일)
  · 좌표·분류: 같은 폴더 catalog_items.json (국문 관광정보 mapx=경도, mapy=위도, lclsSystm1/2)
  · 여수는 진단된 장소가 0곳이라 빠진다 → 10개 지역
  ⚠️ 문턱 실측(threshold.py)은 9/15 스냅샷(이름 키)이었다. 여기는 좌표가 필요해 하루 앞선 ID 키 캐시를 쓴다.
     또 이 캐시는 9/15의 "자기 지역부터 찾기" 수정 전이라 다른 지역 값을 받은 장소가 몇 곳 섞여 있을 수 있다(972곳 중 17곳 규모)

■ 제안 규칙 = 지금 코드 (SlotReschedule, 2026-09-17 a981c44)
  · 원래 자리 한적도 ≥ 65면 제안 없음
  · 문턱: 토·일 → 월~금 45, 그 밖 15 (서버처럼 공휴일은 모른다)
  · 옮기기: 대상 날 칸 수 + 1 ≤ max(최다 일차 칸 수, 5). 개선폭 최대, 동점이면 가까운 날 → 이른 날.
           적용하면 원래 날에서 빠지고 **대상 날 끝에 붙는다** (TripProvider MOVE_TO_DAY)
  · 맞바꾸기: 원래 칸 변화 ≥ 문턱 AND 두 칸 합 ≥ 문턱. 합 최대, 동점이면 가까운 날 → 앞 순서.
             적용하면 두 장소가 서로의 자리(순서)에 들어간다

■ 거리
  Haversine 직선거리(반지름 6371km, Distances.betweenKm과 같다). 하루 이동 = 그날 칸들의 순차 거리 합.
  옮기기 Δ = (원래 날 + 대상 날)의 후 − 전.  맞바꾸기 Δ = 두 날의 후 − 전.

■ 코스 모델 (숫자를 보기 전에 정함)
  A. 하루 묶음 코스 — **판단은 이것으로 한다.** 사람이 짜는 코스는 하루가 한 동네에 묶인다(요청서의 "1일차 동쪽, 3일차 서쪽").
     FULL PEAKOFF 생성 제약을 그대로 쓴다: 그날 첫 칸은 무작위, 다음 칸은 직전 칸에서 ≤ 15km(MAX_HOP_KM)이고
     그날 첫 칸에서 ≤ 25km(DAY_RADIUS_KM)인 미사용 장소 중 균등 무작위. 못 채우면 그 코스를 버리고 다시 뽑는다(버린 수 기록).
     점수로 고르지 않는다 — 한적한 곳 위주로 뽑으면 제안 자체가 줄어 분포가 달라진다
  B. 지역 전체 무작위 — 참고용. 문턱 실측과 같은 방식이라 하루가 지역 전체에 흩어져 있다
  공통: 하루 3칸, 2박3일·3박4일, 지역×박수마다 2,000개, 시작일은 창 안 무작위, 시드 고정.
  후보 장소: 진단된 곳 중 코스 후보 분류(EV 제외, VE05·VE09·VE10 제외 — PlaceCategories.isCourseCandidate)

■ 판단 기준 (요청서 그대로 + 비어 있던 수치는 여기서 먼저 정함)
  1. 모델 A 전체 제안의 Δ 중앙값이 −2 ~ +2km 안이면 → 표시할 이유가 없다. 지금 그대로
  2. 모델 A 전체 제안 중 Δ > +10km 비율이 **5% 이상**이면 "유의미" → 그 제안에만 "동선이 N km 늘어나요" 안을 검토
     (요청서에 수치가 없어 숫자를 보기 전에 5%로 박는다 — 제안 스무 개 중 하나)
  · 1과 2가 동시에 해당하면 둘 다 보고하고 결정은 사용자에게 넘긴다(2의 안은 꼬리 제안에만 붙으므로 1과 모순은 아니다)
  3. 이득과 손해가 같이 가는가: 개선폭과 Δ의 스피어만 ρ. |ρ| < 0.1 무관 · 0.1~0.3 약함 · ≥ 0.3 같이 간다.
     개선폭 여유(개선폭 − 문턱) 0~9 / 10~24 / 25+ 구간별 Δ 분포도 함께 본다
  결과를 보고 기준을 바꾸지 않는다.
"""
import datetime, io, json, math, os, random, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(HERE, '..', 'place-scale', 'b2-runs', '20260914_234313', 'snapshots')
REGIONS = [('gyeongju', '경주'), ('jeju', '제주시'), ('seogwipo', '서귀포시'), ('sokcho', '속초'), ('taean', '태안'),
           ('chuncheon', '춘천'), ('gapyeong', '가평'), ('chungju', '충주'), ('tongyeong', '통영'), ('namwon', '남원')]
SEED, TRIALS, PER_DAY, NIGHTS = 20260917, 2000, 3, (2, 3)
QUIET, CAP_FLOOR = 65, 5
LEAVING_WEEKEND, OTHERWISE = 45, 15
MAX_HOP_KM, DAY_RADIUS_KM = 15.0, 25.0
NOT_FOR_COURSE_MID = {'VE05', 'VE09', 'VE10'}


def km(a, b):
    (la1, lo1), (la2, lo2) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def route(day, coord):
    return sum(km(coord[day[i]], coord[day[i + 1]]) for i in range(len(day) - 1))


def weekend(d):
    return d.weekday() >= 5


def min_gain(frm, to):
    return LEAVING_WEEKEND if weekend(frm) and not weekend(to) else OTHERWISE


def load(slug):
    cat = {x['contentid']: x for x in json.load(io.open(os.path.join(RUN, slug, 'catalog_items.json'), encoding='utf-8'))}
    dg = json.load(io.open(os.path.join(RUN, slug, 'diagnosis.json'), encoding='utf-8'))
    dates = [datetime.date.fromisoformat(s) for s in dg['dates']]
    coord, quiet = {}, {}
    for pid, series in dg['quiet'].items():
        c = cat.get(pid)
        if not c or c.get('lclsSystm1') == 'EV' or c.get('lclsSystm2') in NOT_FOR_COURSE_MID:
            continue
        try:
            coord[pid] = (float(c['mapy']), float(c['mapx']))
        except (TypeError, ValueError):
            continue
        quiet[pid] = [series.get(d.isoformat()) for d in dates]
    return dates, coord, quiet


def clustered(rng, pool, coord, days):
    used = set()
    out = []
    for _ in range(days):
        free = [p for p in pool if p not in used]
        if not free:
            return None
        first = rng.choice(free)
        day = [first]
        used.add(first)
        while len(day) < PER_DAY:
            prev = day[-1]
            reach = [p for p in pool if p not in used
                     and km(coord[prev], coord[p]) <= MAX_HOP_KM and km(coord[first], coord[p]) <= DAY_RADIUS_KM]
            if not reach:
                return None
            nxt = rng.choice(reach)
            day.append(nxt)
            used.add(nxt)
        out.append(day)
    return out


def scattered(rng, pool, days):
    picked = rng.sample(pool, days * PER_DAY)
    return [picked[i * PER_DAY:(i + 1) * PER_DAY] for i in range(days)]


def closer(origin, cand, cur):
    a, b = abs(cand - origin), abs(cur - origin)
    return a < b or (a == b and cand < cur)


def proposals(course, trip, quiet_on):
    """course: 일차별 장소 ID 목록. quiet_on(pid, 일차 index) → 한적도|None. SlotReschedule과 같은 판정."""
    days = len(course)
    cap = max(max(len(d) for d in course), CAP_FLOOR)
    slots = [(di, oi, pid) for di, d in enumerate(course) for oi, pid in enumerate(d)]
    out = []
    for di, oi, pid in slots:
        cur = quiet_on(pid, di)
        if cur is None or cur >= QUIET:
            continue
        frm = trip[di]
        best = None
        for e in range(days):
            qv = quiet_on(pid, e)
            if e == di or qv is None or len(course[e]) + 1 > cap:
                continue
            g, t = qv - cur, min_gain(frm, trip[e])
            if g < t:
                continue
            if best is None or g > best[0] or (g == best[0] and closer(di, e, best[1])):
                best = (g, e, t)
        if best:
            out.append(('move', di, oi, best[1], None, best[0], best[2]))
        best = None
        for dj, oj, qid in slots:
            if dj == di:
                continue
            oa, pa, pb = quiet_on(pid, dj), quiet_on(qid, di), quiet_on(qid, dj)
            if oa is None or pa is None or pb is None:
                continue
            t = min_gain(frm, trip[dj])
            og = oa - cur
            if og < t:
                continue
            net = og + (pa - pb)
            if net < t:
                continue
            if best is None or net > best[0] or (net == best[0] and (closer(di, dj, best[1]) or (dj == best[1] and oj < best[2]))):
                best = (net, dj, oj, t)
        if best:
            out.append(('swap', di, oi, best[1], best[2], best[0], best[3]))
    return out


def delta(course, p, coord):
    kind, di, oi, dj, oj, _, _ = p
    before = route(course[di], coord) + route(course[dj], coord)
    a, b = list(course[di]), list(course[dj])
    if kind == 'move':
        b.append(a.pop(oi))
    else:
        a[oi], b[oj] = b[oj], a[oi]
    return route(a, coord) + route(b, coord) - before


def qt(xs, p):
    xs = sorted(xs)
    if not xs:
        return float('nan')
    k = (len(xs) - 1) * p
    f, c = math.floor(k), math.ceil(k)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def spearman(xs, ys):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    if len(xs) < 3:
        return float('nan')
    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else float('nan')


def line(label, rows):
    d = [r['delta'] for r in rows]
    if not d:
        return f'  {label:14s} 제안 0'
    return (f'  {label:14s} n={len(d):6d} · p10 {qt(d, .1):+6.1f} · p25 {qt(d, .25):+6.1f} · 중앙 {qt(d, .5):+6.1f} · '
            f'p75 {qt(d, .75):+6.1f} · p90 {qt(d, .9):+6.1f} · 최대 {max(d):+6.1f} · '
            f'>+5 {sum(x > 5 for x in d) / len(d):5.1%} · >+10 {sum(x > 10 for x in d) / len(d):5.1%} · '
            f'>+20 {sum(x > 20 for x in d) / len(d):5.1%}')


def main():
    rng = random.Random(SEED)
    rows = {'A': [], 'B': []}
    info = []
    for slug, name in REGIONS:
        dates, coord, quiet = load(slug)
        pool = sorted(coord)
        pairs = [km(coord[a], coord[b]) for i, a in enumerate(pool) for b in pool[i + 1:]]
        rejected = 0
        for nights in NIGHTS:
            days = nights + 1
            for model in ('A', 'B'):
                made = 0
                while made < TRIALS:
                    course = clustered(rng, pool, coord, days) if model == 'A' else scattered(rng, pool, days)
                    if course is None:
                        rejected += 1
                        if rejected > TRIALS * 50:
                            raise SystemExit(f'{name}: 묶음 코스를 못 만든다')
                        continue
                    made += 1
                    s = rng.randrange(0, len(dates) - days + 1)
                    trip = dates[s:s + days]

                    def quiet_on(pid, di, s=s):
                        return quiet[pid][s + di]

                    for p in proposals(course, trip, quiet_on):
                        rows[model].append(dict(region=name, nights=nights, kind=p[0], gain=p[5], slack=p[5] - p[6],
                                                minGain=p[6], delta=delta(course, p, coord),
                                                before=route(course[p[1]], coord) + route(course[p[3]], coord)))
        info.append((name, len(pool), qt(pairs, .5), qt(pairs, .9), rejected))

    print('■ 지역 (후보 장소 수 · 장소 쌍 직선거리 중앙/p90 · 묶음 코스에서 버린 시도)')
    for name, n, med, p90, rej in info:
        print(f'  {name:5s} {n:4d}곳 · 중앙 {med:5.1f}km · p90 {p90:5.1f}km · 버림 {rej}')

    for model, title in (('A', '모델 A — 하루 묶음 코스 (판단 기준)'), ('B', '모델 B — 지역 전체 무작위 (참고)')):
        R = rows[model]
        print(f'\n■ {title}  — Δ = 두 날 이동거리 합의 변화(km)')
        base = [r['before'] for r in R]
        print(f'  (참고) 제안이 걸린 두 날의 적용 전 이동거리 합: 중앙 {qt(base, .5):.1f}km · p90 {qt(base, .9):.1f}km')
        print(line('전체', R))
        print(line('옮기기', [r for r in R if r['kind'] == 'move']))
        print(line('맞바꾸기', [r for r in R if r['kind'] == 'swap']))
        for n in NIGHTS:
            print(line(f'{n}박{n + 1}일', [r for r in R if r['nights'] == n]))
        print('  -- 문턱별')
        for t in (LEAVING_WEEKEND, OTHERWISE):
            print(line(f'문턱 {t}', [r for r in R if r['minGain'] == t]))
        print('  -- 개선폭 여유(개선폭 − 문턱)')
        for lo, hi, lab in ((0, 10, '0~9'), (10, 25, '10~24'), (25, 999, '25+')):
            print(line(f'여유 {lab}', [r for r in R if lo <= r['slack'] < hi]))
            for kind, kl in (('move', '옮기기'), ('swap', '맞바꾸기')):
                print(line(f'  {kl}', [r for r in R if lo <= r['slack'] < hi and r['kind'] == kind]))
        for kind, lab in (('move', '옮기기'), ('swap', '맞바꾸기'), (None, '전체')):
            sub = [r for r in R if kind is None or r['kind'] == kind]
            print(f'  스피어만 ρ(개선폭, Δ) {lab}: {spearman([r["gain"] for r in sub], [r["delta"] for r in sub]):+.3f}')
        print('  -- 지역별')
        for _, name in REGIONS:
            sub = [r for r in R if r['region'] == name]
            print(line(name, sub))
            print(line('  옮기기', [r for r in sub if r['kind'] == 'move']))
            print(line('  맞바꾸기', [r for r in sub if r['kind'] == 'swap']))

    R = rows['A']
    d = [r['delta'] for r in R]
    med, over10 = qt(d, .5), sum(x > 10 for x in d) / len(d)
    rho = spearman([r['gain'] for r in R], d)
    print('\n■ 판단 (모델 A 전체)')
    print(f'  1. Δ 중앙값 {med:+.1f}km → ' + ('−2~+2 안: 표시할 이유 없음' if -2 <= med <= 2 else '−2~+2 밖'))
    print(f'  2. Δ > +10km {over10:.1%} → ' + ('5% 이상: 그 제안에만 한 줄 안을 검토' if over10 >= 0.05 else '5% 미만: 유의미하지 않음'))
    print(f'  3. ρ(개선폭, Δ) {rho:+.3f} → ' + ('무관' if abs(rho) < .1 else '약함' if abs(rho) < .3 else '같이 간다'))
    tail = sorted(R, key=lambda r: -r['delta'])[:5]
    print('  꼬리 5건: ' + ' · '.join(
        f"{r['region']} {r['kind']} +{r['gain']} Δ{r['delta']:+.1f}km(두 날 전 {r['before']:.1f}km)" for r in tail))


if __name__ == '__main__':
    main()
