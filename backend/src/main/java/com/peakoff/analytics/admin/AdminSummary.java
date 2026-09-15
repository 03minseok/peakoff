package com.peakoff.analytics.admin;

import java.time.Instant;
import java.util.List;
import java.util.Map;

/**
 * 관리자 페이지 한 화면 분량. 최근 N일 사용 기록을 세어 만든다(2026-09-16).
 *
 * <p><b>감시용이지 추천을 조정하는 도구가 아니다.</b> "자주 뜨는 곳"을 보고 그곳을 더 밀면
 * 2차 쏠림이다 — 이 값들은 분산이 되고 있는지 확인하는 계기판이다.
 *
 * <p>비율은 0~1 실수. 화면이 %로 옮긴다. 분모가 0이면 {@code null}.
 *
 * @param period       집계 기간과 기록 수
 * @param distribution 추천이 분산되는가 — 노출 상위 장소·집중도(HHI)·발견 슬롯
 * @param placeOff     PLACE OFF 전환 — 상태 분포·수락률·출처별·자리별
 * @param timeOff      TIME OFF 전환 — 상태 분포·수락률·평균 이동 일수
 * @param diagnosis    진단 커버리지 — 진단된 칸 비율·못 매긴 이유·지역별
 * @param usage        사용량 — 저장 코스·챗봇 상태
 */
public record AdminSummary(
		Period period,
		Distribution distribution,
		PlaceOff placeOff,
		TimeOff timeOff,
		Diagnosis diagnosis,
		Usage usage) {

	public record Period(int days, Instant since, long eventCount) {
	}

	/**
	 * @param shownCards      뜬 카드 수(발견 포함)
	 * @param distinctPlaces  서로 다른 장소 수
	 * @param hhi             허핀달 지수 Σ(비율²). 1이면 한 곳만 뜬 것, 장소가 고르게 퍼질수록 0에 가깝다
	 * @param topShare        가장 자주 뜬 한 곳의 비율
	 * @param topPlaces       노출 상위 장소
	 * @param discoveryShare  발견 카드가 뜬 카드 중 차지한 비율
	 * @param discoveryAccept 발견 카드가 눌린 비율(발견 노출 대비)
	 */
	public record Distribution(
			long shownCards,
			long distinctPlaces,
			Double hhi,
			Double topShare,
			List<PlaceCount> topPlaces,
			Double discoveryShare,
			Double discoveryAccept) {
	}

	/** @param name 카탈로그에서 찾은 이름. 못 찾으면 id 그대로 */
	public record PlaceCount(String placeId, String name, long count, double share) {
	}

	/**
	 * @param opened       시트가 열려 답이 나간 수
	 * @param statusCounts 상태별 수(RECOMMENDED · ALREADY_QUIET …)
	 * @param recommended  추천이 있었던 수(=RECOMMENDED)
	 * @param accepted     자리를 바꾼 수
	 * @param acceptRate   accepted / recommended
	 * @param bySource     출처별(RELATED · REGIONAL_FALLBACK · DISCOVERY) 노출·수락
	 * @param byPosition   카드 자리별(1·2·3) 노출·수락
	 * @param topOrigins   가장 자주 교체된 원래 장소
	 */
	public record PlaceOff(
			long opened,
			Map<String, Long> statusCounts,
			long recommended,
			long accepted,
			Double acceptRate,
			List<Bucket> bySource,
			List<Bucket> byPosition,
			List<PlaceCount> topOrigins) {
	}

	/** 한 갈래의 노출·수락. {@code rate}는 accepted / shown */
	public record Bucket(String key, long shown, long accepted, Double rate) {
	}

	/**
	 * @param opened       답이 나간 수
	 * @param statusCounts 상태별 수(RECOMMENDED · MARGINAL · CURRENT_BEST …)
	 * @param recommended  더 나은 날이 있었던 수(=RECOMMENDED)
	 * @param accepted     날짜를 옮긴 수
	 * @param acceptRate   accepted / recommended
	 * @param avgDayShift  옮긴 평균 일수(절댓값). 없으면 null
	 * @param avgImprovement 권했을 때 최선 개선폭의 평균
	 */
	public record TimeOff(
			long opened,
			Map<String, Long> statusCounts,
			long recommended,
			long accepted,
			Double acceptRate,
			Double avgDayShift,
			Double avgImprovement) {
	}

	/**
	 * @param count         진단 수
	 * @param slots         칸 수 합
	 * @param diagnosed     한적도가 매겨진 칸
	 * @param diagnosedRate diagnosed / (slots − notTargeted) — 예측 대상 칸 중 매겨진 비율
	 * @param notForecasted 관광지인데 예측 없음(이름 매칭 실패 포함)
	 * @param outOfDate     날짜가 예측 창 밖
	 * @param notTargeted   애초에 예측 대상 아님(음식점·숙박)
	 * @param byRegion      지역별 진단 수와 매겨진 비율
	 */
	public record Diagnosis(
			long count,
			long slots,
			long diagnosed,
			Double diagnosedRate,
			long notForecasted,
			long outOfDate,
			long notTargeted,
			List<RegionCoverage> byRegion) {
	}

	public record RegionCoverage(String region, long count, long slots, long diagnosed, Double diagnosedRate) {
	}

	/**
	 * @param savedCourses  저장된 코스 전체(기간 무관)
	 * @param publicCourses 그중 홈에 나갈 수 있는 것(공개·진단됨)
	 * @param chatAsked     챗봇 질문 수
	 * @param chatStatus    챗봇 답 상태별 수(OK · OFF_TOPIC · TOO_FAR · UNAVAILABLE)
	 */
	public record Usage(long savedCourses, long publicCourses, long chatAsked, Map<String, Long> chatStatus) {
	}
}
