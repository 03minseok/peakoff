package com.peakoff.congestion.domain;

import java.time.DayOfWeek;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * 한 장소가 예측 창 안에서 <b>얼마나 크게 오르내리는가</b>. 집중률 원본값으로 잰다.
 *
 * <h3>왜 이 값이 필요한가</h3>
 * 집중률은 <b>관광지마다 자기 최성수기를 100으로 둔 상대값</b>이다. 그래서 어떤 곳의 집중률 40은
 * "이 장소가 자기 성수기의 40% 수준"이라는 뜻이지 "사람이 적다"는 뜻이 아니다.
 * 성수기에 크게 붐비는 곳이라면 40에서도 사람이 많을 수 있는데, 화면에는 한적도 60 = "보통"으로 뜬다.
 *
 * <p>우리에게 절대 인원 자료는 없다. 대신 <b>진폭</b>은 우리가 실제로 계산할 수 있다 —
 * 이 장소가 창 안에서 자기 최성수기 수준까지 올라가는가({@link #peak}), 그런데 평소에는 낮은가({@link #usual}).
 * 그 둘이 함께 참인 곳을 {@link #peaksHard()}로 가른다.
 *
 * <h3>두 경계는 새로 만든 값이 아니다 (2026-09-16 실측)</h3>
 * {@code analysis/concentration-curve/}에서 이미 재고 정한 조건을 그대로 쓴다.
 * 서비스 지역 10곳·관광지 994곳·관측 29,820건에서 이 모양이 42.3%였고,
 * 그중 규모가 대형인 곳이 73곳이었다({@code RESULTS.md} 보강 2).
 * <ul>
 *   <li>{@link #PEAK_RATE} 90 — 100이 자기 최성수기라는 <b>자료의 닻</b>에서 바로 나온다. "최성수기의 90% 수준"</li>
 *   <li>{@link #USUAL_RATE} 65 — 한적도로 뒤집으면 35, 곧 {@link CongestionLevel#MODERATE_THRESHOLD}다.
 *       "평소에는 화면에 보통·한적으로 보인다"와 같은 말이라 별도의 경계를 세우지 않았다</li>
 * </ul>
 *
 * <h3>⚠️ 평일에 공휴일이 섞인다</h3>
 * 실측은 연휴·공휴일을 뺀 월~금으로 쟀지만 <b>서버에는 공휴일 표가 없다.</b> 그것 하나 때문에
 * 손으로 관리하는 날짜 목록을 들이지 않았다 — 해마다 고쳐야 하고, 잊으면 조용히 어긋난다.
 * 대신 월~금을 전부 평일로 본다. 연휴가 중앙값을 끌어올리므로 <b>대상이 줄어드는 쪽</b>이다:
 * 같은 자료에서 73곳 → 70곳이 되고 빠지는 셋은 서귀포(산방산탄산온천·제주아트서커스·카멜리아힐)다.
 * 덜 붙이는 실수가 잘못 붙이는 실수보다 낫다.
 *
 * <h3>⚠️ 창이 움직이면 값도 움직인다</h3>
 * 예측 창은 조회 시점부터 24~30일이고 같은 날짜의 값도 갱신된다. 그래서 이 판정은 <b>파일에 굳히지 않고</b>
 * 매번 계산한다. 여름에만 최성수기를 찍는 곳은 가을 창에서 {@link #peak}가 90에 못 미쳐 대상이 아니다 —
 * 지금 자료로 말할 수 있는 것까지만 말한다.
 *
 * @param peak  창 안 집중률의 최댓값
 * @param usual 월~금 집중률의 중앙값
 */
public record SeasonSwing(double peak, double usual) {

	/** 자기 최성수기(100)의 90% 수준. 자료의 닻에서 바로 나온 값이다. */
	public static final double PEAK_RATE = 90.0;

	/** 한적도로 뒤집으면 35 — 화면에 보통·한적으로 보이는 구간의 경계와 같다. */
	public static final double USUAL_RATE = 100.0 - CongestionLevel.MODERATE_THRESHOLD;

	/**
	 * 날짜별 집중률에서 진폭을 잰다.
	 *
	 * <p>월~금 값이 하나도 없으면 <b>판단을 보류한다</b>(빈 값). 주말만 남은 창에서
	 * "평소"를 말할 수 없는데, 그때 전체 중앙값으로 대신하면 주말 값이 평소인 척하게 된다.
	 *
	 * @param ratesByDate 날짜 → 집중률 원본값(0~100). 비어 있으면 빈 값
	 */
	public static Optional<SeasonSwing> of(Map<LocalDate, Double> ratesByDate) {
		if (ratesByDate == null || ratesByDate.isEmpty()) {
			return Optional.empty();
		}
		List<Double> weekdays = new ArrayList<>();
		double peak = Double.NEGATIVE_INFINITY;
		for (Map.Entry<LocalDate, Double> entry : ratesByDate.entrySet()) {
			double rate = entry.getValue();
			peak = Math.max(peak, rate);
			if (isWeekday(entry.getKey())) {
				weekdays.add(rate);
			}
		}
		if (weekdays.isEmpty()) {
			return Optional.empty();
		}
		return Optional.of(new SeasonSwing(peak, median(weekdays)));
	}

	/**
	 * 성수기에는 자기 최성수기 수준까지 오르는데 평소에는 한적해 보이는가.
	 *
	 * <p>⚠️ 이 값이 참이라고 해서 "지금 붐빈다"는 뜻이 아니다. 그 날짜의 혼잡은 한적도가 말하고,
	 * 이것은 <b>이 장소가 날에 따라 크게 달라진다</b>는 사실만 말한다.
	 */
	public boolean peaksHard() {
		return peak >= PEAK_RATE && usual <= USUAL_RATE;
	}

	/** 월~금. 공휴일은 가르지 않는다 — 클래스 주석 참고. */
	private static boolean isWeekday(LocalDate date) {
		DayOfWeek day = date.getDayOfWeek();
		return day != DayOfWeek.SATURDAY && day != DayOfWeek.SUNDAY;
	}

	/** 짝수 개면 가운데 둘의 평균. 분석 스크립트(파이썬 {@code statistics.median})와 같은 규칙이라야 숫자가 맞는다. */
	private static double median(List<Double> values) {
		Collections.sort(values);
		int size = values.size();
		int mid = size / 2;
		return size % 2 == 1 ? values.get(mid) : (values.get(mid - 1) + values.get(mid)) / 2.0;
	}
}
