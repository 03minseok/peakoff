# -*- coding: utf-8 -*-
"""기간 안 날짜 재배치 — "옮겨 간 자리의 앞·뒤 장소와 15km 이상이면 제안하지 않는다" 규칙의 실측.

⚠️ 검증용. 공사 추가 호출 없음. 코드 변경 없음. 코스·자료·제안 규칙은 distance.py / distance_cap.py와 같다(같은 시드 → 같은 코스 40,000개).

■ 규칙 (2026-09-17 사용자 결정 "15km 필터로 가자 — 바꾼 장소의 앞·뒤와 15km 이상이면 표시하지 않음")
  · 옮기기: 그 장소는 대상 날 **끝**에 붙는다 → 앞 장소(대상 날의 마지막 칸)와의 거리. 대상 날이 비어 있으면 비교할 곳이 없어 통과
            원래 날은 빠진 자리의 앞·뒤가 이어지지만 새로 들어온 장소가 아니라 보지 않는다
            (삼각부등식상 이어진 구간은 원래 두 구간의 합보다 길 수 없다)
  · 맞바꾸기: 두 장소가 다 자리를 옮긴다 → 둘 다 본다. A는 B 자리의 앞·뒤, B는 A 자리의 앞·뒤
  · 앞·뒤에는 예측 없는 칸(음식점 등)도 포함한다 — 동선은 모든 칸이 만든다 (이 모델은 전부 예측 있는 칸이다)
  · 15km **이상**이면 제외 (사용자 문장 그대로). 고르기 전에 뺀다 — 6절과 같은 문법
  · 15는 FULL PEAKOFF의 MAX_HOP_KM(직전 칸 → 다음 칸 ≤ 15km)과 같은 값·같은 뜻이다

■ 판단 기준 (6절과 같다, 숫자 보기 전)
  ① 코스당 제안 < 1 → 기각 ② 어느 지역이라도 코스당 < 1 → 기각 ③ 개선폭 상위 25% 걸러짐 ≥ 전체 × 1.2 → 기각
"""
import collections, random

import distance as d


LIMIT_KM = 15.0


def neighbor_max(course, kind, di, oi, dj, oj, coord):
    """옮긴 장소(들)와 새 자리 앞·뒤 장소 사이 거리 중 최댓값. 비교할 곳이 없으면 0."""
    worst = 0.0
    if kind == 'move':
        pid = course[di][oi]
        if course[dj]:
            worst = d.km(coord[pid], coord[course[dj][-1]])
        return worst
    a, b = course[di][oi], course[dj][oj]
    for moved, day, pos in ((a, course[dj], oj), (b, course[di], oi)):
        for k in (pos - 1, pos + 1):
            if 0 <= k < len(day):
                worst = max(worst, d.km(coord[moved], coord[day[k]]))
    return worst


def candidates(course, trip, quiet_on, coord):
    """distance_cap.candidates와 같되, 넷째 값이 두 날 합 대신 앞·뒤 최대 거리다."""
    out = []
    days = len(course)
    cap = max(max(len(x) for x in course), d.CAP_FLOOR)
    slots = [(di, oi, pid) for di, x in enumerate(course) for oi, pid in enumerate(x)]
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
            moves.append(((-g, abs(e - di), e), g, d.delta(course, p, coord), neighbor_max(course, 'move', di, oi, e, None, coord)))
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
            swaps.append(((-net, abs(dj - di), dj, oj), net, d.delta(course, p, coord), neighbor_max(course, 'swap', di, oi, dj, oj, coord)))
        out.append((moves, swaps))
    return out


def pick(cands, gate):
    ok = [c for c in cands if gate(c)]
    return min(ok, key=lambda c: c[0]) if ok else None


def main():
    rng = random.Random(d.SEED)
    courses = []
    for slug, name in d.REGIONS:
        dates, coord, quiet = d.load(slug)
        pool = sorted(coord)
        for nights in d.NIGHTS:
            days = nights + 1
            for model in ('A', 'B'):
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
                    courses.append((name, nights, candidates(course, trip, lambda pid, di, s=s: quiet[pid][s + di], coord)))

    gates = [('필터 없음', lambda c: True),
             ('앞·뒤 < 15km (결정안)', lambda c: c[3] < LIMIT_KM),
             ('참고: 두 날 합 Δ ≤ +15km (6절)', lambda c: c[2] <= 15)]
    top_cut = {}
    for kind, idx in (('move', 0), ('swap', 1)):
        gs = [b[1] for _, _, slots in courses for s in slots if (b := pick(s[idx], gates[0][1]))]
        top_cut[kind] = d.qt(gs, .75)
    regions = [n for _, n in d.REGIONS]

    for label, gate in gates:
        n = len(courses)
        tot = collections.Counter(); reg = collections.Counter(); regc = collections.Counter()
        nights_c = collections.Counter(); nights_n = collections.Counter()
        reg_nights = collections.Counter(); reg_nights_n = collections.Counter()
        empty = collections.Counter(); gains = {'move': [], 'swap': []}
        removed = collections.Counter(); seen = collections.Counter(); dl = []
        for name, nights, slots in courses:
            regc[name] += 1; nights_n[nights] += 1; reg_nights_n[(name, nights)] += 1
            cnt = 0
            for s in slots:
                for kind, idx in (('move', 0), ('swap', 1)):
                    b = pick(s[idx], gates[0][1])
                    if not b:
                        continue
                    f = pick(s[idx], gate)
                    top = b[1] >= top_cut[kind]
                    seen['all'] += 1; seen['top'] += top
                    if f:
                        tot[kind] += 1; cnt += 1; gains[kind].append(f[1]); dl.append(f[2])
                    else:
                        removed['all'] += 1; removed['top'] += top
            reg[name] += cnt; nights_c[nights] += cnt; reg_nights[(name, nights)] += cnt
            empty[name] += cnt == 0; empty['_all'] += cnt == 0
        pc = (tot['move'] + tot['swap']) / n
        pr = {r: reg[r] / regc[r] for r in regions}
        ra = removed['all'] / seen['all']; rt = removed['top'] / seen['top']
        print(f'\n■ {label}')
        print(f"  코스당 {pc:.2f} (옮기기 {tot['move'] / n:.2f} · 맞바꾸기 {tot['swap'] / n:.2f}) · 2박3일 {nights_c[2] / nights_n[2]:.2f} · 3박4일 {nights_c[3] / nights_n[3]:.2f}"
              f" · 제안 0 코스 {empty['_all'] / n:.1%}")
        print(f"  남은 개선폭 중앙 옮기기 {d.qt(gains['move'], .5):.0f} · 맞바꾸기 {d.qt(gains['swap'], .5):.0f} · 걸러짐 전체 {ra:.1%} / 상위 25% {rt:.1%}")
        print(f"  남은 제안의 두 날 합 Δ: 중앙 {d.qt(dl, .5):+.1f} · p90 {d.qt(dl, .9):+.1f} · 최대 {max(dl):+.1f} · >+10km {sum(x > 10 for x in dl) / len(dl):.1%}")
        print('  지역 코스당 / 제안0 / 2박3일: ' + ' · '.join(
            f"{r} {pr[r]:.2f}/{empty[r] / regc[r]:.0%}/{reg_nights[(r, 2)] / reg_nights_n[(r, 2)]:.2f}" for r in regions))
        if label != '필터 없음':
            fails = []
            if pc < 1: fails.append('① 코스당 1 미만')
            low = [r for r in regions if pr[r] < 1]
            if low: fails.append('② ' + ', '.join(f'{r} {pr[r]:.2f}' for r in low))
            if rt >= ra * 1.2: fails.append(f'③ 상위 {rt:.1%} ≥ 전체 {ra:.1%}×1.2')
            print('  판단: ' + ('통과' if not fails else '기각 — ' + ' · '.join(fails)))


if __name__ == '__main__':
    main()
