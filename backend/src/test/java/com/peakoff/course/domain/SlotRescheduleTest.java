package com.peakoff.course.domain;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import com.peakoff.course.domain.SlotReschedule.Candidate;
import com.peakoff.course.domain.SlotReschedule.Stop;
import com.peakoff.course.domain.SlotReschedule.Suggestion;
import com.peakoff.course.service.CourseDraftService;
import com.peakoff.place.domain.Place;
import com.peakoff.place.domain.PlaceCategory;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 기간 안 날짜 재배치 판정 — <b>옮기기는 그 칸의 개선폭, 맞바꾸기는 두 칸 합, 문턱은 방향별, 먼 자리는 뺀다</b>.
 *
 * <p>값(45 / 15 / 15km)은 분석이 정했다({@code analysis/slot-reschedule/RESULTS.md}, 2026-09-17).
 * 여기서 잠그는 것은 <b>합으로 판단하는가</b>(맞바꾸기의 함정), <b>상한이 도는가</b>, <b>방향이 문턱을 고르는가</b>,
 * <b>옮겨 간 자리의 앞·뒤 거리를 고르기 전에 보는가</b>다 —
 * 어느 하나가 풀리면 총점이 떨어지는 맞바꾸기가 권해지거나, 하루가 여섯 칸이 되거나, 섬 건너편으로 보내는 제안이 뜬다.
 */
class SlotRescheduleTest {

	/** 2026-09-18(금)부터 2박 3일 — 금·토·일. 토→금은 "주말에서 나감"이 아니고 토→일은 주말→주말이다. */
	private static final LocalDate FRI = LocalDate.of(2026, 9, 18);
	/** 2026-09-21(월)부터 — 월·화·수, 세 날이 다 평일이라 문턱이 늘 15다. */
	private static final LocalDate MON = LocalDate.of(2026, 9, 21);
	private static final int DAYS = 3;

	/** 위도 1도 = 6371km × π / 180. 이 기준점에서 북쪽으로 km만큼 떨어진 좌표를 만든다. */
	private static final double BASE_LAT = 33.5;
	private static final double KM_PER_LAT_DEGREE = 6371.0 * Math.PI / 180;
	private static final PlaceCategory NATURE = new PlaceCategory("NA01", "자연관광지");

	private static Candidate at(int day, int order, String name, Map<Integer, Integer> byDay) {
		return new Candidate(day, order, name.toLowerCase(), name, byDay);
	}

	private static Place placeNorth(String id, double km) {
		return new Place(id, id, BASE_LAT + km / KM_PER_LAT_DEGREE, 126.5, NATURE, null);
	}

	/**
	 * 일차별 칸 수만큼 경로를 만든다. 모든 칸이 한 지점(거리 0)이고, 후보가 선 칸은 그 후보의 장소다.
	 * {@code far}에 "일차:순서" → km를 주면 그 칸만 북쪽으로 옮긴다.
	 */
	private static Map<Integer, List<Stop>> route(List<Candidate> candidates, Map<String, Double> far, int... counts) {
		Map<Integer, List<Stop>> routes = new HashMap<>();
		for (int day = 1; day <= counts.length; day++) {
			List<Stop> stops = new ArrayList<>();
			for (int order = 1; order <= counts[day - 1]; order++) {
				int d = day;
				int o = order;
				String id = candidates.stream().filter(c -> c.day() == d && c.order() == o)
						.map(Candidate::placeId).findFirst().orElse("filler-" + day + "-" + order);
				stops.add(new Stop(order, placeNorth(id, far.getOrDefault(day + ":" + order, 0.0))));
			}
			routes.put(day, stops);
		}
		return routes;
	}

	private static List<Suggestion> run(List<Candidate> candidates, LocalDate start, int... counts) {
		return SlotReschedule.suggest(candidates, route(candidates, Map.of(), counts), start, DAYS);
	}

	private static Suggestion of(List<Suggestion> out, String placeId) {
		return out.stream().filter(s -> s.placeId().equals(placeId)).findFirst().orElseThrow();
	}

	@Test
	@DisplayName("옮기기 — 토요일 칸이 평일로 45 이상 오르면 권한다")
	void moveLeavingWeekend() {
		// 토(2일차) 20 → 금(1일차) 70: +50, 주말→평일이라 45가 문턱
		Candidate bulguksa = at(2, 1, "불국사", Map.of(1, 70, 2, 20, 3, 30));

		List<Suggestion> out = run(List.of(bulguksa), FRI, 3, 3, 3);

		assertThat(out).hasSize(1);
		assertThat(out.get(0).move()).hasValueSatisfying(move -> {
			assertThat(move.toDay()).isEqualTo(1);
			assertThat(move.gain()).isEqualTo(50);
			assertThat(move.minGain()).isEqualTo(SlotRescheduleStandard.MIN_GAIN_LEAVING_WEEKEND);
		});
	}

	@Test
	@DisplayName("옮기기 — 주말에서 평일로는 44면 안 되고, 평일 사이는 15면 된다 (방향이 문턱을 고른다)")
	void thresholdDependsOnDirection() {
		Candidate weekend = at(2, 1, "A", Map.of(1, 64, 2, 20));            // 토→금 +44
		Candidate weekday = at(1, 1, "B", Map.of(1, 20, 3, 35));            // 금→일: 평일→주말은 "그 밖" +15

		List<Suggestion> out = run(List.of(weekend, weekday), FRI, 3, 3, 3);

		assertThat(out).extracting(Suggestion::placeId).containsExactly("b");
		assertThat(out.get(0).move()).hasValueSatisfying(move ->
				assertThat(move.minGain()).isEqualTo(SlotRescheduleStandard.MIN_GAIN_OTHERWISE));
	}

	@Test
	@DisplayName("옮기기 — 대상 날이 상한에 닿아 있으면 그 날로는 권하지 않는다")
	void moveRespectsDayCap() {
		Candidate origin = at(1, 1, "A", Map.of(1, 10, 2, 90, 3, 80));
		// 2일차가 이미 5칸(상한) — 3일차(4칸)만 가능. 3일차 +70도 문턱을 넘으므로 그쪽으로 간다
		List<Suggestion> out = run(List.of(origin), FRI, 1, 5, 4);

		assertThat(out.get(0).move()).hasValueSatisfying(move -> assertThat(move.toDay()).isEqualTo(3));

		// 사용자가 이미 6칸을 넣은 날이 있으면 상한이 6으로 올라 2일차(5칸)도 받는다
		List<Suggestion> loose = run(List.of(origin), FRI, 6, 5, 4);
		assertThat(loose.get(0).move()).hasValueSatisfying(move -> assertThat(move.toDay()).isEqualTo(2));
	}

	@Test
	@DisplayName("맞바꾸기 — 상대가 내려가는 만큼을 뺀 합이 문턱을 넘어야 한다")
	void swapJudgesBySum() {
		// 원래(토 20 → 금 70: +50) · 상대 X(금 80 → 토 30: −50) → 합 0 → 안 됨
		// 상대 Y(금 60 → 토 55: −5) → 합 +45 → 주말→평일 문턱 45에 딱 걸린다
		Candidate origin = at(2, 1, "불국사", Map.of(1, 70, 2, 20));
		Candidate x = at(1, 1, "X", Map.of(1, 80, 2, 30));
		Candidate y = at(1, 2, "Y", Map.of(1, 60, 2, 55));

		Suggestion s = of(run(List.of(origin, x, y), FRI, 3, 3, 3), "불국사");

		assertThat(s.swap()).hasValueSatisfying(swap -> {
			assertThat(swap.withPlaceName()).isEqualTo("Y");
			assertThat(swap.netGain()).isEqualTo(45);
			assertThat(swap.originAfter()).isEqualTo(70);
			assertThat(swap.partnerAfter()).isEqualTo(55);
		});
	}

	@Test
	@DisplayName("맞바꾸기 — 합이 커도 카드가 붙는 칸 자체가 문턱을 못 넘으면 권하지 않는다")
	void swapRequiresOriginToClearThreshold() {
		// 월·화·수(전부 평일, 문턱 15). A는 화→월 +7뿐인데 상대 B가 월→화 +50이라 합은 57
		Candidate origin = at(2, 1, "A", Map.of(1, 27, 2, 20));
		Candidate partner = at(1, 1, "B", Map.of(1, 10, 2, 60));

		List<Suggestion> out = run(List.of(origin, partner), MON, 3, 3, 3);

		// A의 카드에는 서지 않고, B의 카드에는 B 자신의 이득(+50 ≥ 15)으로 선다
		assertThat(out.stream().filter(o -> o.placeId().equals("a")).findFirst()).isEmpty();
		assertThat(of(out, "b").swap()).hasValueSatisfying(swap -> assertThat(swap.netGain()).isEqualTo(57));

		// 원래 칸이 정확히 문턱(15)이면 된다
		Candidate exact = at(2, 1, "C", Map.of(1, 35, 2, 20));
		assertThat(of(run(List.of(exact, partner), MON, 3, 3, 3), "c").swap()).isPresent();
	}

	@Test
	@DisplayName("동선 — 대상 날 마지막 장소에서 15km 이상이면 그 날로는 옮기지 않고, 다음으로 좋은 날로 간다")
	void moveSkipsDayWhoseLastStopIsFar() {
		// 화(2일차) 20 → 월 +50 · 수 +30. 월요일 마지막 칸(3번)만 20km 떨어져 있다 → 수요일로
		Candidate origin = at(2, 1, "A", Map.of(1, 70, 2, 20, 3, 50));
		List<Candidate> cs = List.of(origin);

		List<Suggestion> out = SlotReschedule.suggest(cs, route(cs, Map.of("1:3", 20.0), 3, 3, 3), MON, DAYS);
		assertThat(out.get(0).move()).hasValueSatisfying(move -> assertThat(move.toDay()).isEqualTo(3));

		// 월요일의 앞 칸(1·2번)이 멀어도 상관없다 — 끝에 붙으므로 마지막 칸만 본다
		List<Suggestion> firstFar = SlotReschedule.suggest(cs, route(cs, Map.of("1:1", 20.0, "1:2", 20.0), 3, 3, 3), MON, DAYS);
		assertThat(firstFar.get(0).move()).hasValueSatisfying(move -> assertThat(move.toDay()).isEqualTo(1));

		// 두 날 다 멀면 옮기기가 없다
		List<Suggestion> bothFar = SlotReschedule.suggest(cs, route(cs, Map.of("1:3", 20.0, "3:3", 20.0), 3, 3, 3), MON, DAYS);
		assertThat(bothFar).isEmpty();
	}

	@Test
	@DisplayName("동선 — 15km 이상이면 막고 그 아래면 통과한다 (경계는 막는 쪽)")
	void neighborLimitBoundary() {
		Candidate origin = at(2, 1, "A", Map.of(1, 70, 2, 20));
		List<Candidate> cs = List.of(origin);

		assertThat(SlotReschedule.suggest(cs, route(cs, Map.of("1:3", 14.9), 3, 3), MON, 2)).hasSize(1);
		assertThat(SlotReschedule.suggest(cs, route(cs, Map.of("1:3", 15.1), 3, 3), MON, 2)).isEmpty();
		assertThat(SlotRescheduleStandard.tooFarToJoin(placeNorth("x", 0), placeNorth("y", 15.0 + 1e-6))).isTrue();
	}

	@Test
	@DisplayName("동선 — 빈 날로 옮기면 비교할 장소가 없어 거리로 막지 않는다")
	void emptyTargetDayIsNotBlockedByDistance() {
		// 원래 칸이 다른 칸들에서 30km 떨어져 있어도, 3일차가 비어 있으면 그 날로는 간다
		Candidate origin = at(1, 1, "A", Map.of(1, 20, 2, 70, 3, 70));
		List<Candidate> cs = List.of(origin);

		List<Suggestion> out = SlotReschedule.suggest(cs, route(cs, Map.of("1:1", 30.0), 3, 3, 0), MON, DAYS);

		assertThat(out.get(0).move()).hasValueSatisfying(move -> assertThat(move.toDay()).isEqualTo(3));
	}

	@Test
	@DisplayName("동선 — 맞바꾸기는 두 장소가 다 옮기므로 어느 쪽이든 새 자리 앞·뒤가 멀면 권하지 않는다")
	void swapChecksBothDirections() {
		// 월·화. A(화 2번) 20 → 월 60(+40). B(월 2번) 30 → 화 30(0). 합 +40
		Candidate a = at(2, 2, "A", Map.of(1, 60, 2, 20));
		Candidate b = at(1, 2, "B", Map.of(1, 30, 2, 30));
		List<Candidate> cs = List.of(a, b);

		// 모두 한 지점이면 권한다
		assertThat(of(SlotReschedule.suggest(cs, route(cs, Map.of(), 3, 3), MON, 2), "a").swap()).isPresent();

		// A가 들어갈 월요일 자리의 앞(1번)이 멀다 → 막힘
		List<Suggestion> intoFar = SlotReschedule.suggest(cs, route(cs, Map.of("1:1", 20.0), 3, 3), MON, 2);
		assertThat(of(intoFar, "a").swap()).isEmpty();

		// B가 들어갈 화요일 자리의 뒤(3번)가 멀다 → A의 자리는 가까워도 막힘
		List<Suggestion> partnerFar = SlotReschedule.suggest(cs, route(cs, Map.of("2:3", 20.0), 3, 3), MON, 2);
		assertThat(of(partnerFar, "a").swap()).isEmpty();
	}

	@Test
	@DisplayName("이미 한적한 자리(65 이상)에는 아무것도 권하지 않는다")
	void quietOriginIsLeftAlone() {
		Candidate origin = at(1, 1, "A", Map.of(1, 65, 2, 100, 3, 100));

		assertThat(run(List.of(origin), FRI, 3, 3, 3)).isEmpty();
	}

	@Test
	@DisplayName("자료가 없는 날(예측 창 밖)은 후보에서 빠진다")
	void daysWithoutForecastAreSkipped() {
		// 3일차 자료가 없다 — 표에 키 자체가 없다. 2일차(+50, 주말→주말이라 문턱 15)만 후보다
		Candidate origin = at(1, 1, "A", Map.of(1, 10, 2, 60));

		List<Suggestion> out = run(List.of(origin), FRI, 3, 3, 3);

		assertThat(out.get(0).move()).hasValueSatisfying(move -> assertThat(move.toDay()).isEqualTo(2));
	}

	@Test
	@DisplayName("동점이면 지금 날에 가까운 날, 그래도 같으면 이른 날")
	void tieBreaksTowardNearerThenEarlier() {
		// 월·화·수 — 세 날이 다 평일이라 방향 문턱이 같다(15). 화(2일차) 20 → 월·수 둘 다 +20, 거리도 같다 → 이른 월
		Candidate origin = at(2, 1, "A", Map.of(1, 40, 2, 20, 3, 40));

		List<Suggestion> out = run(List.of(origin), MON, 3, 3, 3);

		assertThat(out.get(0).move()).hasValueSatisfying(move -> assertThat(move.toDay()).isEqualTo(1));

		// 화(2일차) 20 → 월 +20 · 수 +30이면 큰 쪽(수)
		Candidate bigger = at(2, 1, "B", Map.of(1, 40, 2, 20, 3, 50));
		assertThat(run(List.of(bigger), MON, 3, 3, 3).get(0).move())
				.hasValueSatisfying(move -> assertThat(move.toDay()).isEqualTo(3));
	}

	@Test
	@DisplayName("상수 — 상한 바닥은 설문 밀도 '알차게'의 하루 상한, 앞·뒤 거리 상한은 설문 코스의 한 칸 이동 상한과 같다")
	void standardsReuseSurveyValues() {
		assertThat(SlotRescheduleStandard.DAY_CAP_FLOOR).isEqualTo(5);
		assertThat(SlotRescheduleStandard.dayCap(3)).isEqualTo(5);
		assertThat(SlotRescheduleStandard.dayCap(7)).isEqualTo(7);
		assertThat(SlotRescheduleStandard.MAX_NEIGHBOR_KM).isEqualTo(CourseDraftService.MAX_HOP_KM);
	}
}
