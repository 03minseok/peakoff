package com.peakoff.congestion.domain;

import java.time.LocalDate;
import java.util.LinkedHashMap;
import java.util.Map;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 진폭 판정 — <b>창 안 최댓값 ≥ 90 이고 월~금 중앙값 ≤ 65</b>.
 *
 * <p>값은 분석이 정했다({@code analysis/concentration-curve/RESULTS.md}, 2026-09-16).
 * 여기서 잠그는 것은 <b>경계가 어느 쪽에 붙는가</b>와 <b>평일을 어떻게 세는가</b>다 —
 * 중앙값을 평균으로 바꾸거나 주말을 섞으면 대상이 조용히 늘어난다.
 * 화면에는 문구 한 줄이라 눈으로는 알 수 없는 종류의 고장이다.
 */
class SeasonSwingTest {

	/** 2026-09-14(월)부터 하루씩. 요일을 눈으로 셀 수 있게 월요일로 시작한다. */
	private static final LocalDate MONDAY = LocalDate.of(2026, 9, 14);

	private static Map<LocalDate, Double> series(double... rates) {
		Map<LocalDate, Double> byDate = new LinkedHashMap<>();
		for (int i = 0; i < rates.length; i++) {
			byDate.put(MONDAY.plusDays(i), rates[i]);
		}
		return byDate;
	}

	@Test
	@DisplayName("최댓값 90 이상이고 평일 중앙값 65 이하면 진폭이 크다")
	void peaksHard() {
		// 월~금 30 · 토 95 — 주말에만 자기 최성수기로 오르는 곳
		SeasonSwing swing = SeasonSwing.of(series(30, 30, 30, 30, 30, 95, 40)).orElseThrow();

		assertThat(swing.peak()).isEqualTo(95.0);
		assertThat(swing.usual()).isEqualTo(30.0);
		assertThat(swing.peaksHard()).isTrue();
	}

	@Test
	@DisplayName("경계값은 둘 다 포함이다 — 최댓값 90, 평일 중앙값 65")
	void boundariesAreInclusive() {
		assertThat(SeasonSwing.of(series(65, 65, 65, 65, 65, 90, 60)).orElseThrow().peaksHard()).isTrue();

		// 하나라도 넘으면 대상이 아니다
		assertThat(SeasonSwing.of(series(65, 65, 65, 65, 65, 89.9, 60)).orElseThrow().peaksHard()).isFalse();
		assertThat(SeasonSwing.of(series(65.1, 65.1, 65.1, 65.1, 65.1, 90, 60)).orElseThrow().peaksHard()).isFalse();
	}

	@Test
	@DisplayName("평일이 늘 붐비는 곳은 대상이 아니다 — 진폭이 아니라 그냥 붐비는 곳이다")
	void alwaysBusyIsNotSwing() {
		SeasonSwing swing = SeasonSwing.of(series(88, 90, 92, 88, 90, 98, 95)).orElseThrow();

		assertThat(swing.peaksHard()).isFalse();
	}

	@Test
	@DisplayName("최성수기까지 오르지 않는 곳은 대상이 아니다 — 여름에만 100을 찍는 곳이 이 창에서 이렇다")
	void neverPeaksInWindow() {
		SeasonSwing swing = SeasonSwing.of(series(20, 20, 20, 20, 20, 70, 65)).orElseThrow();

		assertThat(swing.peak()).isEqualTo(70.0);
		assertThat(swing.peaksHard()).isFalse();
	}

	@Test
	@DisplayName("평소는 월~금만 센다 — 주말이 섞이면 중앙값이 올라가 대상에서 빠진다")
	void usualCountsWeekdaysOnly() {
		// 월~금 20 · 토·일 95. 전체 중앙값이면 20이 아니라 더 큰 값이 된다
		SeasonSwing swing = SeasonSwing.of(series(20, 20, 20, 20, 20, 95, 95)).orElseThrow();

		assertThat(swing.usual()).isEqualTo(20.0);
	}

	@Test
	@DisplayName("평일이 짝수 개면 가운데 둘의 평균이다 — 분석 스크립트와 같은 규칙")
	void evenCountUsesMeanOfMiddleTwo() {
		// 월 10 · 화 20 · 수 30 · 목 40 → 중앙값 25
		SeasonSwing swing = SeasonSwing.of(series(10, 20, 30, 40)).orElseThrow();

		assertThat(swing.usual()).isEqualTo(25.0);
	}

	@Test
	@DisplayName("월~금 값이 하나도 없으면 판단을 보류한다 — 주말 값을 평소라고 말하지 않는다")
	void weekendOnlyIsUnknown() {
		Map<LocalDate, Double> weekendOnly = Map.of(
				LocalDate.of(2026, 9, 19), 95.0,   // 토
				LocalDate.of(2026, 9, 20), 90.0);  // 일

		assertThat(SeasonSwing.of(weekendOnly)).isEmpty();
	}

	@Test
	@DisplayName("자료가 없으면 빈 값이다")
	void emptyInput() {
		assertThat(SeasonSwing.of(Map.of())).isEmpty();
		assertThat(SeasonSwing.of(null)).isEmpty();
	}

	@Test
	@DisplayName("평소 경계는 한적도 35(보통의 하한)와 같은 자다 — 따로 굴러다니는 숫자가 아니다")
	void usualBoundaryFollowsModerateThreshold() {
		assertThat(SeasonSwing.USUAL_RATE).isEqualTo(100.0 - CongestionLevel.MODERATE_THRESHOLD);
	}

	@Test
	@DisplayName("공휴일도 평일로 센다 — 연휴가 중앙값을 끌어올려 대상이 줄어드는 쪽이다")
	void holidaysCountAsWeekdays() {
		/*
		 * 서버에 공휴일 표가 없어 월~금을 전부 평일로 센다. 연휴가 평일 중앙값을 끌어올리므로
		 * 연휴를 뺐을 때보다 대상이 줄어든다 — 실측에서 73곳 → 70곳이었다(서귀포 셋이 빠졌다).
		 * 평일 사흘은 20인데 연휴 나흘이 95라, 연휴를 빼면 중앙값 20(대상)이고 함께 세면 95(대상 아님)다.
		 */
		Map<LocalDate, Double> byDate = new LinkedHashMap<>();
		byDate.put(LocalDate.of(2026, 9, 21), 20.0);  // 월
		byDate.put(LocalDate.of(2026, 9, 22), 20.0);  // 화
		byDate.put(LocalDate.of(2026, 9, 23), 20.0);  // 수
		byDate.put(LocalDate.of(2026, 9, 24), 95.0);  // 목 · 추석
		byDate.put(LocalDate.of(2026, 9, 25), 95.0);  // 금 · 추석
		byDate.put(LocalDate.of(2026, 10, 5), 95.0);  // 월 · 대체공휴일
		byDate.put(LocalDate.of(2026, 10, 9), 95.0);  // 금 · 한글날

		SeasonSwing swing = SeasonSwing.of(byDate).orElseThrow();

		assertThat(swing.usual()).isEqualTo(95.0);
		assertThat(swing.peaksHard()).isFalse();
	}
}
