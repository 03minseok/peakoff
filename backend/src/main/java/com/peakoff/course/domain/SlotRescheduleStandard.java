package com.peakoff.course.domain;

import java.time.DayOfWeek;
import java.time.LocalDate;

import com.peakoff.course.domain.survey.ItineraryDensity;
import com.peakoff.place.domain.Distances;
import com.peakoff.place.domain.Place;

/**
 * 여행 기간 안에서 장소 하나를 다른 날로 옮기라고 권하기 위한 기준.
 *
 * <h3>무엇과 다른가</h3>
 * TIME OFF({@code DateAlternativeService})는 여행 날짜를 통째로 민다. 여기는 <b>여행 기간은 그대로 두고</b>
 * "3박 4일 안에 불국사는 가고 싶다"인 사람에게 그 장소만 기간 안의 다른 날로 보내는 자리다.
 * 판정은 {@link SlotReschedule}이 하고, 이 클래스는 그 판정이 보는 값만 든다.
 *
 * <h3>문턱이 둘인 이유 (2026-09-17 실측, {@code analysis/slot-reschedule/RESULTS.md})</h3>
 * 무작위 코스 40,000개에서 옮기기 제안을 "어느 날에서 어느 날로"로 갈라 세니 <b>어느 문턱에서든 9할이 주말→평일</b>이었다.
 * 요일 효과가 커서 주말에서 빠져나오는 이동은 어떤 문턱이든 쉽게 넘고, 평일 사이의 차이는 작아 같은 문턱을 못 넘는다.
 * 문턱을 하나로 두면 주말이 정한 값이 되어 <b>평일 여행자에게는 거의 뜨지 않는 기능</b>이 된다(단일 +35에서 평일만 코스 0.29개).
 * <ul>
 *   <li>{@link #MIN_GAIN_LEAVING_WEEKEND} 45 — 토·일에서 평일로. "코스당 한두 개" 규칙(코스당 평균이 처음 2 이하가 되는 값)이 고른 값</li>
 *   <li>{@link #MIN_GAIN_OTHERWISE} 15 — 그 밖의 방향. 이쪽은 +10에서도 코스당 1개에 못 미쳐 규칙이 값을 못 박았고,
 *       합계가 코스당 2개 안팎이 되는 쪽(+10이면 2.9개, +15면 2.4개)을 골랐다 — 이 한 칸은 실측이 아니라 판단이다</li>
 * </ul>
 * 결과: 주말 낀 코스 2.6개 · 평일만 코스 2.1개 · 2박3일 1.7개 · 3박4일 3.2개(옮기기, 코스당).
 *
 * <p>⚠️ PLACE OFF의 +10을 그대로 쓰지 않는다. 그 값은 <b>서로 다른 두 장소</b> 사이의 차이라 약하다고 본 것이고,
 * 여기는 <b>같은 장소의 두 날짜</b>라 최대 피크 기준이 같아 15점이 "자기 피크의 15%만큼 덜 붐빈다"는 뜻을 갖는다.
 * 그런데도 +10으로 두면 기간 안의 인접한 날끼리라 코스당 4개씩 떠서 참견이 된다.
 *
 * <h3>⚠️ 서버는 토·일만 안다</h3>
 * 공휴일 표를 들이지 않았다(해마다 손으로 고쳐야 하고 잊으면 조용히 어긋난다). 그래서 추석 목·금에서 나가는 이동은
 * "그 밖" 문턱(15)을 받는다 — 붐비는 날에서 빠져나오는 제안이 <b>더 쉽게</b> 뜨는 쪽이라 방향은 맞다.
 * 반대로 평일에서 연휴로 들어가는 이동은 한적도 자체가 낮아 걸리지 않는다. 요일 효과는 날짜별 한적도에 이미 들어 있다.
 */
public final class SlotRescheduleStandard {

	/** 토·일에서 평일로 옮길 때 필요한 최소 개선폭. */
	public static final int MIN_GAIN_LEAVING_WEEKEND = 45;

	/** 그 밖의 방향(평일→평일 · 주말→주말 · 평일→주말)의 최소 개선폭. */
	public static final int MIN_GAIN_OTHERWISE = 15;

	/**
	 * 옮긴 뒤 하루가 가질 수 있는 칸 수의 바닥값. 설문 밀도 "알차게"의 하루 상한을 그대로 쓴다 — 새 숫자가 아니다.
	 *
	 * <p>실제 상한은 {@link #dayCap(int)} — 사용자가 이미 6칸을 넣은 날이 있으면 그 밀도를 존중한다.
	 */
	public static final int DAY_CAP_FLOOR = ItineraryDensity.PACKED.maxSlotsPerDay();

	/**
	 * 옮겨 간 장소와 새 자리 앞·뒤 장소 사이의 직선거리 상한. <b>이 값 이상</b>이면 그 날·그 상대로는 권하지 않는다.
	 *
	 * <h3>왜 (2026-09-17 실측 → 사용자 결정, {@code analysis/slot-reschedule/RESULTS.md} 5~7절)</h3>
	 * 한적도만 보고 권하면 하루가 한 동네에 묶인 코스에서 제안을 적용했을 때 두 날 이동거리 합이 중앙 +4.6km,
	 * <b>+10km 넘게 느는 제안이 36.5%</b>였다(제주시·서귀포·태안 6~7할). 한적도는 날짜의 성질이고 거리는 그날 묶인 동네의 성질이라
	 * 개선폭과 무관해(ρ −0.05) 개선폭으로는 거를 수 없다.
	 * 이 문을 걸면 코스당 제안 4.21 → 2.78개, 남은 제안의 두 날 합 증가가 중앙 +0.2 · 최대 +38km로 준다.
	 * 개선폭 상위 25%는 오히려 덜 걸러진다(26.4% vs 전체 33.9%) — 큰 개선이 있는 칸은 문턱을 넘는 날이 여럿이라 가까운 쪽이 남는다.
	 *
	 * <p>15는 새 숫자가 아니다 — 설문 코스를 만들 때 직전 칸 → 다음 칸 상한({@code CourseDraftService.MAX_HOP_KM})과 같은 값·같은 뜻이다.
	 *
	 * <p>⚠️ <b>필터일 뿐 점수가 아니다.</b> 고르기 전에 후보를 빼고, 남은 것 중에서는 여전히 개선폭으로만 고른다
	 * (PLACE OFF의 15km 상한과 같은 문법).
	 * ⚠️ 넓은 지역의 짧은 여행은 제안이 적다 — 2박3일 제주시 0.88개 · 서귀포 0.80개(코스당, 실측 모델).
	 */
	public static final double MAX_NEIGHBOR_KM = 15.0;

	private SlotRescheduleStandard() {
	}

	/** 두 장소를 이어 붙이기에 너무 먼가 — {@link #MAX_NEIGHBOR_KM} 이상이면 참. */
	public static boolean tooFarToJoin(Place a, Place b) {
		return Distances.betweenKm(a, b) >= MAX_NEIGHBOR_KM;
	}

	/**
	 * {@code from}에서 {@code to}로 옮길 때 넘어야 하는 개선폭.
	 *
	 * <p>맞바꾸기에도 같은 자를 쓴다 — 카드가 붙는 칸(원래 자리)이 옮겨 가는 방향으로 정한다.
	 */
	public static int minGainFor(LocalDate from, LocalDate to) {
		return isWeekend(from) && !isWeekend(to) ? MIN_GAIN_LEAVING_WEEKEND : MIN_GAIN_OTHERWISE;
	}

	/**
	 * 옮긴 뒤 어느 날도 넘지 않아야 하는 칸 수.
	 *
	 * @param maxSlotsInAnyDay 지금 코스에서 가장 많은 날의 칸 수 (예측 없는 칸도 센다 — 밥집도 하루의 일정이다)
	 */
	public static int dayCap(int maxSlotsInAnyDay) {
		return Math.max(maxSlotsInAnyDay, DAY_CAP_FLOOR);
	}

	/** 토·일. 공휴일은 모른다 — 클래스 주석 참고. */
	public static boolean isWeekend(LocalDate date) {
		DayOfWeek day = date.getDayOfWeek();
		return day == DayOfWeek.SATURDAY || day == DayOfWeek.SUNDAY;
	}
}
