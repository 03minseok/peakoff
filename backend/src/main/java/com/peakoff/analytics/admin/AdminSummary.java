package com.peakoff.analytics.admin;

import java.time.Instant;
import java.time.LocalDate;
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
 * @param daily        날짜별 기록 수 — 기간의 모든 날이 빠짐없이 선다(없는 날은 0)
 * @param distribution 추천이 분산되는가 — 노출 상위 장소·집중도(HHI)·발견 슬롯
 * @param placeOff     PLACE OFF 전환 — 상태 분포·수락률·출처별·자리별
 * @param timeOff      TIME OFF 전환 — 상태 분포·수락률·평균 이동 일수 (여행 날짜를 통째로 옮기는 것만)
 * @param reschedule   기간 안 날짜 재배치 — 옮기기 · 맞바꾸기 티켓의 노출과 수락
 * @param diagnosis    진단 커버리지 — 진단된 칸 비율·못 매긴 이유·지역별
 * @param usage        사용량 — 저장 코스·챗봇 상태
 */
public record AdminSummary(
		Period period,
		List<DailyCount> daily,
		Distribution distribution,
		PlaceOff placeOff,
		TimeOff timeOff,
		Reschedule reschedule,
		Diagnosis diagnosis,
		Usage usage) {

	public record Period(int days, Instant since, long eventCount) {
	}

	/**
	 * 하루치 기록 수. 날짜는 서버 시계(서울) 기준이다.
	 *
	 * @param diagnosed        코스 진단
	 * @param shownCards       PLACE OFF에 뜬 카드
	 * @param placeOffAccepted 장소를 바꿈
	 * @param timeOffAccepted  여행 날짜를 통째로 옮김
	 * @param rescheduleAccepted 기간 안에서 장소를 다른 날로 옮기거나 맞바꿈
	 */
	public record DailyCount(LocalDate date, long diagnosed, long shownCards, long placeOffAccepted,
			long timeOffAccepted, long rescheduleAccepted) {
	}

	/**
	 * @param shownCards      뜬 카드 수(발견 포함)
	 * @param distinctPlaces  서로 다른 장소 수
	 * @param hhi             허핀달 지수 Σ(비율²). 1이면 한 곳만 뜬 것, 장소가 고르게 퍼질수록 0에 가깝다
	 * @param effectivePlaces 유효 장소 수 1/HHI — "노출이 사실상 몇 곳에 고르게 퍼진 셈인가".
	 *                        HHI와 같은 값을 읽기 쉬운 단위로 뒤집은 것이고 새 지표가 아니다
	 * @param topShare        가장 자주 뜬 한 곳의 비율
	 * @param topPlaces       노출 상위 장소
	 * @param byRegion        지역별 분산. 지역마다 후보 수가 달라 전체 HHI 하나로는 한 지역의 쏠림이 묻힌다
	 * @param discoveryShare  발견 카드가 뜬 카드 중 차지한 비율
	 * @param discoveryAccept 발견 카드가 눌린 비율(발견 노출 대비)
	 */
	public record Distribution(
			long shownCards,
			long distinctPlaces,
			Double hhi,
			Double effectivePlaces,
			Double topShare,
			List<PlaceCount> topPlaces,
			List<RegionDistribution> byRegion,
			Double discoveryShare,
			Double discoveryAccept) {
	}

	/**
	 * 한 지역 안에서 본 분산. 값의 뜻은 {@link Distribution}과 같고 모수만 그 지역의 노출이다.
	 *
	 * @param topPlace 그 지역에서 가장 자주 뜬 한 곳의 이름
	 * @param accepted 그 지역 카드 중 실제로 바꾼 수
	 */
	public record RegionDistribution(
			String region,
			long shownCards,
			long distinctPlaces,
			Double hhi,
			Double effectivePlaces,
			Double topShare,
			String topPlace,
			long accepted) {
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
	 * 기간 안 날짜 재배치. 이 제안은 진단 화면이 뜰 때마다 저절로 받아 오므로 노출이 헤프게 쌓인다 —
	 * 수락률을 PLACE OFF(사용자가 시트를 열어야 뜬다)와 나란히 견주지 않는다.
	 *
	 * @param answers  제안이 하나라도 실려 나간 답의 수
	 * @param shown    뜬 티켓 수(옮기기 + 맞바꾸기)
	 * @param accepted 누른 티켓 수
	 * @param byKind   종류별(MOVE 옮기기 · SWAP 맞바꾸기) 노출·수락
	 * @param avgGain  뜬 티켓의 평균 개선폭(옮기기는 그 칸, 맞바꾸기는 두 칸 순개선)
	 * @param byRegion 지역별 노출·수락. 넓은 지역은 앞·뒤 15km 필터에 걸려 제안이 드물다
	 */
	public record Reschedule(long answers, long shown, long accepted, Double acceptRate,
			List<Bucket> byKind, Double avgGain, List<Bucket> byRegion) {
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
