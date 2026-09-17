package com.peakoff.course.domain;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import com.peakoff.course.domain.SlotReschedule.Candidate;
import com.peakoff.course.domain.SlotReschedule.Suggestion;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 기간 안 날짜 재배치 판정 — <b>옮기기는 그 칸의 개선폭, 맞바꾸기는 두 칸 합, 문턱은 방향별</b>.
 *
 * <p>값(45 / 15)은 분석이 정했다({@code analysis/slot-reschedule/RESULTS.md}, 2026-09-17).
 * 여기서 잠그는 것은 <b>합으로 판단하는가</b>(맞바꾸기의 함정), <b>상한이 도는가</b>, <b>방향이 문턱을 고르는가</b>다 —
 * 어느 하나가 풀리면 총점이 떨어지는 맞바꾸기가 권해지거나 하루가 여섯 칸이 된다.
 */
class SlotRescheduleTest {

	/** 2026-09-18(금)부터 2박 3일 — 금·토·일. 토→금은 "주말에서 나감"이 아니고 토→일은 주말→주말이다. */
	private static final LocalDate FRI = LocalDate.of(2026, 9, 18);
	private static final int DAYS = 3;

	private static Candidate at(int day, int order, String name, Map<Integer, Integer> byDay) {
		return new Candidate(day, order, name.toLowerCase(), name, byDay);
	}

	private static Map<Integer, Integer> perDay(int... counts) {
		Map<Integer, Integer> map = new java.util.HashMap<>();
		for (int i = 0; i < counts.length; i++) {
			map.put(i + 1, counts[i]);
		}
		return map;
	}

	@Test
	@DisplayName("옮기기 — 토요일 칸이 평일로 45 이상 오르면 권한다")
	void moveLeavingWeekend() {
		// 토(2일차) 20 → 금(1일차) 70: +50, 주말→평일이라 45가 문턱
		Candidate bulguksa = at(2, 1, "불국사", Map.of(1, 70, 2, 20, 3, 30));

		List<Suggestion> out = SlotReschedule.suggest(List.of(bulguksa), perDay(3, 3, 3), FRI, DAYS);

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

		List<Suggestion> out = SlotReschedule.suggest(List.of(weekend, weekday), perDay(3, 3, 3), FRI, DAYS);

		assertThat(out).extracting(Suggestion::placeId).containsExactly("b");
		assertThat(out.get(0).move()).hasValueSatisfying(move ->
				assertThat(move.minGain()).isEqualTo(SlotRescheduleStandard.MIN_GAIN_OTHERWISE));
	}

	@Test
	@DisplayName("옮기기 — 대상 날이 상한에 닿아 있으면 그 날로는 권하지 않는다")
	void moveRespectsDayCap() {
		Candidate origin = at(1, 1, "A", Map.of(1, 10, 2, 90, 3, 80));
		// 2일차가 이미 5칸(상한) — 3일차(4칸)만 가능. 3일차 +70도 문턱을 넘으므로 그쪽으로 간다
		List<Suggestion> out = SlotReschedule.suggest(List.of(origin), perDay(1, 5, 4), FRI, DAYS);

		assertThat(out.get(0).move()).hasValueSatisfying(move -> assertThat(move.toDay()).isEqualTo(3));

		// 사용자가 이미 6칸을 넣은 날이 있으면 상한이 6으로 올라 2일차(5칸)도 받는다
		List<Suggestion> loose = SlotReschedule.suggest(List.of(origin), perDay(6, 5, 4), FRI, DAYS);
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

		List<Suggestion> out = SlotReschedule.suggest(List.of(origin, x, y), perDay(3, 3, 3), FRI, DAYS);
		Suggestion s = out.stream().filter(o -> o.placeId().equals("불국사")).findFirst().orElseThrow();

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
		LocalDate mon = LocalDate.of(2026, 9, 21);
		Candidate origin = at(2, 1, "A", Map.of(1, 27, 2, 20));
		Candidate partner = at(1, 1, "B", Map.of(1, 10, 2, 60));

		List<Suggestion> out = SlotReschedule.suggest(List.of(origin, partner), perDay(3, 3, 3), mon, DAYS);

		// A의 카드에는 서지 않고, B의 카드에는 B 자신의 이득(+50 ≥ 15)으로 선다
		assertThat(out.stream().filter(o -> o.placeId().equals("a")).findFirst()).isEmpty();
		assertThat(out.stream().filter(o -> o.placeId().equals("b")).findFirst()).hasValueSatisfying(b ->
				assertThat(b.swap()).hasValueSatisfying(swap -> assertThat(swap.netGain()).isEqualTo(57)));

		// 원래 칸이 정확히 문턱(15)이면 된다
		Candidate exact = at(2, 1, "C", Map.of(1, 35, 2, 20));
		assertThat(SlotReschedule.suggest(List.of(exact, partner), perDay(3, 3, 3), mon, DAYS).stream()
				.filter(o -> o.placeId().equals("c")).findFirst()).hasValueSatisfying(c -> assertThat(c.swap()).isPresent());
	}

	@Test
	@DisplayName("이미 한적한 자리(65 이상)에는 아무것도 권하지 않는다")
	void quietOriginIsLeftAlone() {
		Candidate origin = at(1, 1, "A", Map.of(1, 65, 2, 100, 3, 100));

		assertThat(SlotReschedule.suggest(List.of(origin), perDay(3, 3, 3), FRI, DAYS)).isEmpty();
	}

	@Test
	@DisplayName("자료가 없는 날(예측 창 밖)은 후보에서 빠진다")
	void daysWithoutForecastAreSkipped() {
		// 3일차 자료가 없다 — 표에 키 자체가 없다. 2일차(+50, 주말→주말이라 문턱 15)만 후보다
		Candidate origin = at(1, 1, "A", Map.of(1, 10, 2, 60));

		List<Suggestion> out = SlotReschedule.suggest(List.of(origin), perDay(3, 3, 3), FRI, DAYS);

		assertThat(out.get(0).move()).hasValueSatisfying(move -> assertThat(move.toDay()).isEqualTo(2));
	}

	@Test
	@DisplayName("동점이면 지금 날에 가까운 날, 그래도 같으면 이른 날")
	void tieBreaksTowardNearerThenEarlier() {
		// 월·화·수 — 세 날이 다 평일이라 방향 문턱이 같다(15). 화(2일차) 20 → 월·수 둘 다 +20, 거리도 같다 → 이른 월
		LocalDate mon = LocalDate.of(2026, 9, 21);
		Candidate origin = at(2, 1, "A", Map.of(1, 40, 2, 20, 3, 40));

		List<Suggestion> out = SlotReschedule.suggest(List.of(origin), perDay(3, 3, 3), mon, DAYS);

		assertThat(out.get(0).move()).hasValueSatisfying(move -> assertThat(move.toDay()).isEqualTo(1));

		// 화(2일차) 20 → 월 +20 · 수 +30이면 큰 쪽(수)
		Candidate bigger = at(2, 1, "B", Map.of(1, 40, 2, 20, 3, 50));
		assertThat(SlotReschedule.suggest(List.of(bigger), perDay(3, 3, 3), mon, DAYS).get(0).move())
				.hasValueSatisfying(move -> assertThat(move.toDay()).isEqualTo(3));
	}

	@Test
	@DisplayName("상수 — 상한 바닥은 설문 밀도 '알차게'의 하루 상한과 같다")
	void capFloorFollowsDensity() {
		assertThat(SlotRescheduleStandard.DAY_CAP_FLOOR).isEqualTo(5);
		assertThat(SlotRescheduleStandard.dayCap(3)).isEqualTo(5);
		assertThat(SlotRescheduleStandard.dayCap(7)).isEqualTo(7);
	}
}
