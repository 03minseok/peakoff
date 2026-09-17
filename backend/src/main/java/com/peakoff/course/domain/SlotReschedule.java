package com.peakoff.course.domain;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;

import com.peakoff.congestion.domain.CongestionLevel;
import com.peakoff.place.domain.Place;

/**
 * 여행 기간 안에서 장소 하나를 다른 날로 옮기면 얼마나 나아지는가 — 칸마다 두 가지 제안을 판정한다.
 *
 * <h3>두 제안</h3>
 * <ul>
 *   <li><b>옮기기</b>({@link Move}) — 그 장소만 다른 날로 보낸다. 원래 날은 한 칸 비고 대상 날은 한 칸 는다.
 *       그 칸의 한적도 변화만 보면 된다. 대신 하루가 너무 빡빡해지지 않게 상한({@link SlotRescheduleStandard#dayCap})을 둔다</li>
 *   <li><b>맞바꾸기</b>({@link Swap}) — 대상 날의 어느 칸과 자리를 바꾼다. 일자별 칸 수가 유지된다.
 *       ⚠️ 원래 자리가 오르는 만큼 상대 칸이 내려갈 수 있다. <b>원래 칸 자체가 문턱을 넘고, 두 칸 변화의 합도</b>
 *       문턱을 넘을 때만 권한다 — 한쪽만 보면 코스 총점이 오히려 떨어지는 맞바꾸기가 나가고,
 *       합만 보면 상대만 좋아지는 맞바꾸기가 이 칸에서 권해진다</li>
 * </ul>
 * 둘 다 자격이면 둘 다 낸다. 어느 쪽이 나은지(일정이 느슨해지는 쪽 / 균형이 유지되는 쪽)는 사용자의 사정이라 고르지 않는다.
 *
 * <h3>새 점수는 없다</h3>
 * 보는 값은 칸마다의 <b>날짜별 한적도</b>뿐이다. 개선폭 = 그 장소의 대상 날 한적도 − 지금 날 한적도.
 * 문턱은 {@link SlotRescheduleStandard}가 방향(주말에서 나가는가)으로 정한다.
 *
 * <h3>권하지 않는 자리</h3>
 * <ul>
 *   <li>지금 자리가 이미 한적({@link CongestionLevel#QUIET_THRESHOLD} 이상) — PLACE OFF·TIME OFF의 ALREADY_QUIET와 같은 자.
 *       이미 잘 고른 사람에게 참견하지 않는다</li>
 *   <li>예측 창 밖 날짜 — 그날 한적도가 없으면 후보에서 빠진다({@link Candidate#quietnessByDay}에 그 날이 없다)</li>
 *   <li>예측이 없는 칸(음식점 등)은 후보도 상대도 아니다. 다만 하루 칸 수와 앞·뒤 거리에는 센다 — 밥집도 그날의 일정이다</li>
 *   <li><b>옮겨 간 자리의 앞·뒤 장소와 {@link SlotRescheduleStandard#MAX_NEIGHBOR_KM} 이상 떨어지는 날·상대</b> — 고르기 전에 뺀다.
 *       옮기기는 대상 날 <b>끝</b>에 붙으니 그날 마지막 장소만 본다(빈 날이면 통과). 원래 날은 빠진 자리의 앞·뒤가 이어질 뿐
 *       새로 들어온 장소가 없어 보지 않는다(이어진 구간은 원래 두 구간의 합보다 길 수 없다).
 *       맞바꾸기는 두 장소가 다 옮기니 둘 다 본다 — 원래 장소는 상대 자리의 앞·뒤와, 상대는 원래 자리의 앞·뒤와</li>
 * </ul>
 *
 * <h3>동점</h3>
 * 개선폭이 같으면 <b>지금 날에 가까운 날</b>, 그래도 같으면 이른 날(TIME OFF와 같은 순서).
 * 맞바꾸기는 그 위에 순서가 앞선 칸.
 */
public final class SlotReschedule {

	private SlotReschedule() {
	}

	/**
	 * 판정 대상 칸. 진단된 칸만 여기에 든다.
	 *
	 * @param day            일차(1부터)
	 * @param order          그 날 안의 순서(1부터)
	 * @param placeId        장소 ID
	 * @param placeName      화면 문구용 이름
	 * @param quietnessByDay 일차 → 그 날짜의 한적도. <b>자료가 있는 날만</b> 담는다(창 밖 날짜는 없다).
	 *                       자기 일차는 반드시 들어 있어야 한다
	 */
	public record Candidate(int day, int order, String placeId, String placeName, Map<Integer, Integer> quietnessByDay) {

		public Candidate {
			Objects.requireNonNull(placeId, "장소 ID는 필수입니다.");
			Objects.requireNonNull(placeName, "장소 이름은 필수입니다.");
			quietnessByDay = Map.copyOf(Objects.requireNonNull(quietnessByDay, "날짜별 한적도는 필수입니다."));
			if (!quietnessByDay.containsKey(day)) {
				throw new IllegalArgumentException("자기 일차의 한적도가 없는 칸은 판정할 수 없습니다. place=" + placeName);
			}
		}

		public int quietness() {
			return quietnessByDay.get(day);
		}
	}

	/**
	 * 하루 경로의 한 칸. 예측이 없는 칸도 든다 — 칸 수 상한과 앞·뒤 거리를 여기서 읽는다.
	 *
	 * @param order 그 날 안의 순서
	 * @param place 좌표를 가진 장소
	 */
	public record Stop(int order, Place place) {

		public Stop {
			Objects.requireNonNull(place, "장소는 필수입니다.");
		}
	}

	/** 옮기기 제안. */
	public record Move(int toDay, LocalDate toDate, int quietness, int gain, int minGain) {
	}

	/**
	 * 맞바꾸기 제안.
	 *
	 * @param originAfter   원래 자리의 장소가 대상 날로 가면 갖게 될 한적도
	 * @param partnerBefore 상대 장소의 지금 한적도
	 * @param partnerAfter  상대 장소가 원래 자리의 날로 오면 갖게 될 한적도
	 * @param netGain       (originAfter − 원래) + (partnerAfter − partnerBefore). 이것이 문턱을 넘어야 한다
	 */
	public record Swap(int toDay, LocalDate toDate, int withOrder, String withPlaceId, String withPlaceName,
			int originAfter, int partnerBefore, int partnerAfter, int netGain, int minGain) {
	}

	/** 한 칸의 결과. 둘 다 비어 있으면 응답에 싣지 않는다. */
	public record Suggestion(int day, int order, String placeId, Optional<Move> move, Optional<Swap> swap) {

		public boolean hasAny() {
			return move.isPresent() || swap.isPresent();
		}
	}

	/**
	 * @param candidates 진단된 칸들
	 * @param routeByDay 일차 → 그 날의 <b>전체</b> 칸(예측 없는 칸 포함). 칸 수 상한과 앞·뒤 거리에 쓴다.
	 *                   순서는 {@link Stop#order()}로 다시 세우므로 들어온 차례는 상관없다. 후보 칸은 반드시 들어 있어야 한다
	 * @param startDate  여행 시작일. 일차 → 날짜로 바꾸고 방향(주말 여부)을 본다
	 * @param days       여행 일수
	 */
	public static List<Suggestion> suggest(List<Candidate> candidates, Map<Integer, List<Stop>> routeByDay,
			LocalDate startDate, int days) {
		Map<Integer, List<Stop>> routes = new HashMap<>();
		routeByDay.forEach((day, stops) -> routes.put(day,
				stops.stream().sorted(Comparator.comparingInt(Stop::order)).toList()));
		int cap = SlotRescheduleStandard.dayCap(routes.values().stream().mapToInt(List::size).max().orElse(0));
		List<Suggestion> out = new ArrayList<>();
		for (Candidate origin : candidates) {
			if (CongestionLevel.fromQuietness(origin.quietness()) == CongestionLevel.QUIET) {
				continue;
			}
			Suggestion suggestion = new Suggestion(origin.day(), origin.order(), origin.placeId(),
					bestMove(origin, routes, cap, startDate, days),
					bestSwap(origin, candidates, routes, startDate));
			if (suggestion.hasAny()) {
				out.add(suggestion);
			}
		}
		return Collections.unmodifiableList(out);
	}

	private static Optional<Move> bestMove(Candidate origin, Map<Integer, List<Stop>> routes, int cap,
			LocalDate startDate, int days) {
		LocalDate fromDate = dateOf(startDate, origin.day());
		Place moving = placeAt(routes, origin.day(), origin.order());
		Move best = null;
		for (int day = 1; day <= days; day++) {
			Integer quietness = origin.quietnessByDay().get(day);
			List<Stop> target = routes.getOrDefault(day, List.of());
			if (day == origin.day() || quietness == null || target.size() + 1 > cap) {
				continue;
			}
			if (!target.isEmpty() && SlotRescheduleStandard.tooFarToJoin(moving, target.get(target.size() - 1).place())) {
				continue;   // 대상 날 끝에 붙는다 — 그날 마지막 장소에서 너무 멀면 그 날로는 권하지 않는다
			}
			LocalDate toDate = dateOf(startDate, day);
			int gain = quietness - origin.quietness();
			int minGain = SlotRescheduleStandard.minGainFor(fromDate, toDate);
			if (gain < minGain) {
				continue;
			}
			Move move = new Move(day, toDate, quietness, gain, minGain);
			if (best == null || gain > best.gain() || (gain == best.gain() && closer(origin.day(), day, best.toDay()))) {
				best = move;
			}
		}
		return Optional.ofNullable(best);
	}

	private static Optional<Swap> bestSwap(Candidate origin, List<Candidate> candidates, Map<Integer, List<Stop>> routes,
			LocalDate startDate) {
		LocalDate fromDate = dateOf(startDate, origin.day());
		Place originPlace = placeAt(routes, origin.day(), origin.order());
		Swap best = null;
		for (Candidate partner : candidates) {
			if (partner.day() == origin.day()) {
				continue;
			}
			Integer originAfter = origin.quietnessByDay().get(partner.day());
			Integer partnerAfter = partner.quietnessByDay().get(origin.day());
			if (originAfter == null || partnerAfter == null) {
				continue;
			}
			if (farFromNeighbors(originPlace, routes, partner.day(), partner.order())
					|| farFromNeighbors(placeAt(routes, partner.day(), partner.order()), routes, origin.day(), origin.order())) {
				continue;   // 두 장소가 다 자리를 옮긴다 — 어느 쪽이든 새 자리 앞·뒤에서 너무 멀면 권하지 않는다
			}
			LocalDate toDate = dateOf(startDate, partner.day());
			int minGain = SlotRescheduleStandard.minGainFor(fromDate, toDate);
			int originGain = originAfter - origin.quietness();
			if (originGain < minGain) {
				/*
				 * 카드가 붙는 칸 자체가 옮기기와 같은 문턱을 넘어야 한다 (2026-09-17, 사용자 결정).
				 * 처음엔 "오르기만 하면"(> 0)이었는데, 합은 문턱을 넘지만 이 칸은 +2뿐이고 상대만 +33인
				 * 제안이 나왔다 — 그 카드에서 "2점 오르니 바꾸라"고 권하는 셈이다. 상대가 크게 좋아지는 맞바꾸기는
				 * 상대의 카드에서 그쪽의 이득으로 권해진다.
				 */
				continue;
			}
			int netGain = originGain + (partnerAfter - partner.quietness());
			if (netGain < minGain) {
				continue;
			}
			Swap swap = new Swap(partner.day(), toDate, partner.order(), partner.placeId(), partner.placeName(),
					originAfter, partner.quietness(), partnerAfter, netGain, minGain);
			if (best == null || netGain > best.netGain()
					|| (netGain == best.netGain() && (closer(origin.day(), partner.day(), best.toDay())
					|| (partner.day() == best.toDay() && partner.order() < best.withOrder())))) {
				best = swap;
			}
		}
		return Optional.ofNullable(best);
	}

	/** 그 날 그 순서 칸의 장소. 후보 칸이 경로에 없으면 부른 쪽의 실수다. */
	private static Place placeAt(Map<Integer, List<Stop>> routes, int day, int order) {
		return routes.getOrDefault(day, List.of()).stream()
				.filter(stop -> stop.order() == order)
				.findFirst()
				.map(Stop::place)
				.orElseThrow(() -> new IllegalArgumentException("경로에 없는 칸입니다. day=" + day + ", order=" + order));
	}

	/**
	 * {@code incoming}이 그 날 {@code order} 칸의 자리에 들어가면 앞·뒤 장소 중 하나라도 너무 먼가.
	 * 그 칸에 있던 장소는 나가므로 보지 않는다.
	 */
	private static boolean farFromNeighbors(Place incoming, Map<Integer, List<Stop>> routes, int day, int order) {
		List<Stop> stops = routes.getOrDefault(day, List.of());
		for (int i = 0; i < stops.size(); i++) {
			if (stops.get(i).order() != order) {
				continue;
			}
			return (i > 0 && SlotRescheduleStandard.tooFarToJoin(incoming, stops.get(i - 1).place()))
					|| (i + 1 < stops.size() && SlotRescheduleStandard.tooFarToJoin(incoming, stops.get(i + 1).place()));
		}
		throw new IllegalArgumentException("경로에 없는 칸입니다. day=" + day + ", order=" + order);
	}

	/** 새 후보 날이 지금 것보다 원래 날에 가깝거나, 같은 거리면 더 이른가. */
	private static boolean closer(int originDay, int candidate, int current) {
		int a = Math.abs(candidate - originDay);
		int b = Math.abs(current - originDay);
		return a < b || (a == b && candidate < current);
	}

	private static LocalDate dateOf(LocalDate startDate, int day) {
		return startDate.plusDays(day - 1L);
	}
}
