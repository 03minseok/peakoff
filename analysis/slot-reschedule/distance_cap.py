# -*- coding: utf-8 -*-
"""기간 안 날짜 재배치 — 동선 상한을 필터로 걸면 제안이 얼마나 남는가.

⚠️ 검증용. 공사 추가 호출 없음. 코드 변경 없음. 자료·코스·거리·제안 규칙은 distance.py와 같다
   (9/14 서버 진단 캐시 + 카탈로그 좌표, 모델 A = 하루가 한 동네에 묶인 코스, 같은 시드로 같은 코스를 다시 만든다).

■ 필터를 거는 자리 (숫자를 보기 전에 정함)
  · **고르기 전에 뺀다.** 상한을 넘는 대상 날(옮기기)·상대 칸(맞바꾸기)을 후보에서 빼고, 남은 것 중 지금 규칙대로 최선을 고른다.
    PLACE OFF의 15km 상한이 점수 매기기 전의 문인 것과 같은 문법이다. 거리는 점수에 섞지 않는다(순서는 개선폭 그대로).
  · 참고로 "고른 뒤 버림"(1등이 상한을 넘으면 그 칸은 제안 없음)도 코스당 개수만 함께 적는다

■ 상한
  A. 절대: 두 날 이동거리 합의 증가 Δ ≤ +5 / +10 / +15 / +20km
  B. 상대: Δ ≤ 두 날의 적용 전 이동거리 합 × 30% / 50% / 100%
     ("그날 원래 이동거리"를 두 날 합으로 읽는다 — Δ가 두 날 합이라 같은 자로 잰다)

■ 판단 기준 (요청서 + 비어 있던 수치를 여기서 정함)
  1. 코스당 제안(옮기기 + 맞바꾸기 개수, 제안 없는 코스 포함 평균)이 전체에서 1 미만 → 무의미 → 기각
  2. 어느 한 지역이라도 코스당 제안이 1 미만 → 기각 (요청서의 "제주시 0.2개" 예를 1번과 같은 자로 지역에 적용)
  3. 개선폭 상위 제안이 유독 많이 걸러짐 → 기각
     · 상위 = 필터 없을 때 뜬 제안 중 개선폭 상위 25% (옮기기·맞바꾸기 각각의 분위로)
     · 걸러짐 = 필터 뒤 그 칸에 같은 종류의 제안이 아예 없음 (다른 날·상대로 바뀌어 남으면 걸러진 것이 아니다)
     · 유독 = 상위 25%의 걸러진 비율 ≥ 전체 걸러진 비율 × 1.2
  결과를 보고 상한이나 기준을 바꾸지 않는다.
"""
import collections, random

import distance as d

CAPS = [('절대 +5km', 'abs', 5), ('절대 +10km', 'abs', 10), ('절대 +15km', 'abs', 15), ('절대 +20km', 'abs', 20),
        ('상대 +30%', 'rel', .30), ('상대 +50%', 'rel', .50), ('상대 +100%', 'rel', 1.00)]


def allowed(cap, delta, before):
    if cap is None:
        return True
    _, kind, v = cap
    return delta <= v if kind == 'abs' else delta <= before * v


def candidates(course, trip, quiet_on, coord):
    """칸마다 자격 있는 옮기기·맞바꾸기 후보 전부(개선폭 문턱은 이미 통과). 정렬 키는 SlotReschedule과 같다."""
    days = len(course)
    cap = max(max(len(x) for x in course), d.CAP_FLOOR)
    slots = [(di, oi, pid) for di, x in enumerate(course) for oi, pid in enumerate(x)]
    out = []
    for di, oi, pid in slots:
        cur = quiet_on(pid, di)
        if cur is None or cur >= d.QUIET:
            continue
        frm = trip[di]
        moves, swaps = [], []
        for e in range(days):
            qv = quiet_on(pid, e)
            if e == di or qv is None or len(course[e]) + 1 > cap:
                continue
            g = qv - cur
            if g < d.min_gain(frm, trip[e]):
                continue
            p = ('move', di, oi, e, None, g, 0)
            moves.append(((-g, abs(e - di), e), g, d.delta(course, p, coord),
                          d.route(course[di], coord) + d.route(course[e], coord)))
        for dj, oj, qid in slots:
            if dj == di:
                continue
            oa, pa, pb = quiet_on(pid, dj), quiet_on(qid, di), quiet_on(qid, dj)
            if oa is None or pa is None or pb is None:
                continue
            t = d.min_gain(frm, trip[dj])
            og = oa - cur
            if og < t:
                continue
            net = og + (pa - pb)
            if net < t:
                continue
            p = ('swap', di, oi, dj, oj, net, 0)
            swaps.append(((-net, abs(dj - di), dj, oj), net, d.delta(course, p, coord),
                          d.route(course[di], coord) + d.route(course[dj], coord)))
        out.append((moves, swaps))
    return out


def pick(cands, cap):
    ok = [c for c in cands if allowed(cap, c[2], c[3])]
    return min(ok, key=lambda c: c[0]) if ok else None


def qt(xs, p):
    return d.qt(xs, p) if xs else float('nan')


def main():
    rng = random.Random(d.SEED)
    courses = []   # (region, [(moves, swaps) per slot])
    for slug, name in d.REGIONS:
        dates, coord, quiet = d.load(slug)
        pool = sorted(coord)
        for nights in d.NIGHTS:
            days = nights + 1
            for model in ('A', 'B'):          # distance.py와 같은 난수 소비 순서 — 같은 코스가 나온다
                made = 0
                while made < d.TRIALS:
                    course = d.clustered(rng, pool, coord, days) if model == 'A' else d.scattered(rng, pool, days)
                    if course is None:
                        continue
                    made += 1
                    s = rng.randrange(0, len(dates) - days + 1)
                    if model != 'A':
                        continue
                    trip = dates[s:s + days]
                    courses.append((name, candidates(course, trip, lambda pid, di, s=s: quiet[pid][s + di], coord)))

    # 필터 없음 — 기준선과 상위 25% 경계
    base = {'move': [], 'swap': []}
    for _, slots in courses:
        for moves, swaps in slots:
            m, w = pick(moves, None), pick(swaps, None)
            if m:
                base['move'].append(m[1])
            if w:
                base['swap'].append(w[1])
    top_cut = {k: qt(v, .75) for k, v in base.items()}
    print(f"■ 상위 25% 경계(필터 없음): 옮기기 개선폭 ≥ {top_cut['move']:.0f} · 맞바꾸기 합 ≥ {top_cut['swap']:.0f}")

    regions = [n for _, n in d.REGIONS]
    header = ('안', '코스당 전체', '옮기기', '맞바꾸기', '제안 0 코스', '고른 뒤 버림(참고)', '남은 개선폭 중앙 옮/맞', 'p75 옮/맞',
              '걸러짐 전체/상위25%', '최소 지역')
    print('\n' + ' | '.join(header))
    region_rows = {}
    verdicts = []
    for cap in [None] + CAPS:
        label = '필터 없음' if cap is None else cap[0]
        n_course = len(courses)
        tot = collections.Counter()
        per_region = collections.Counter()
        region_courses = collections.Counter()
        empty = 0
        after_drop = 0
        gains = {'move': [], 'swap': []}
        removed = collections.Counter()
        top_total = collections.Counter()
        for name, slots in courses:
            region_courses[name] += 1
            count = 0
            for moves, swaps in slots:
                for kind, cands in (('move', moves), ('swap', swaps)):
                    b = pick(cands, None)
                    if not b:
                        continue
                    f = pick(cands, cap)
                    is_top = b[1] >= top_cut[kind]
                    top_total['all'] += 1
                    top_total['top'] += is_top
                    if f:
                        tot[kind] += 1
                        count += 1
                        gains[kind].append(f[1])
                    else:
                        removed['all'] += 1
                        removed['top'] += is_top
                    if allowed(cap, b[2], b[3]):
                        after_drop += 1
            per_region[name] += count
            empty += count == 0
        rate_all = removed['all'] / top_total['all']
        rate_top = removed['top'] / top_total['top'] if top_total['top'] else 0
        pr = {r: per_region[r] / region_courses[r] for r in regions}
        region_rows[label] = pr
        worst = min(pr, key=pr.get)
        per_course = (tot['move'] + tot['swap']) / n_course
        print(f"{label} | {per_course:.2f} | {tot['move'] / n_course:.2f} | {tot['swap'] / n_course:.2f} | {empty / n_course:.1%} | "
              f"{after_drop / n_course:.2f} | {qt(gains['move'], .5):.0f}/{qt(gains['swap'], .5):.0f} | "
              f"{qt(gains['move'], .75):.0f}/{qt(gains['swap'], .75):.0f} | {rate_all:.1%}/{rate_top:.1%} | {worst} {pr[worst]:.2f}")
        if cap is not None:
            fails = []
            if per_course < 1:
                fails.append('1. 코스당 1 미만')
            low = [r for r in regions if pr[r] < 1]
            if low:
                fails.append('2. 지역 1 미만: ' + ', '.join(f'{r} {pr[r]:.2f}' for r in low))
            if rate_all > 0 and rate_top >= rate_all * 1.2:
                fails.append(f'3. 상위 25% 걸러짐 {rate_top:.1%} ≥ 전체 {rate_all:.1%}×1.2')
            verdicts.append((label, fails))

    print('\n■ 지역별 코스당 제안(옮기기+맞바꾸기)')
    print('안 | ' + ' | '.join(regions))
    for label, pr in region_rows.items():
        print(f'{label} | ' + ' | '.join(f'{pr[r]:.2f}' for r in regions))

    print('\n■ 지역별 제안 0 코스 비율')
    print('안 | ' + ' | '.join(regions))
    for cap in [None] + CAPS:
        label = '필터 없음' if cap is None else cap[0]
        emp = collections.Counter()
        cnt = collections.Counter()
        for name, slots in courses:
            cnt[name] += 1
            if not any(pick(c, cap) for moves, swaps in slots for c in (moves, swaps)):
                emp[name] += 1
        print(f'{label} | ' + ' | '.join(f'{emp[r] / cnt[r]:.0%}' for r in regions))

    print('\n■ 판단')
    for label, fails in verdicts:
        print(f"  {label}: " + ('통과' if not fails else '기각 — ' + ' · '.join(fails)))


if __name__ == '__main__':
    main()
