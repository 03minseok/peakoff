package com.peakoff.recommendation.dto;

import java.util.List;

import com.peakoff.place.dto.PlaceResponse;
import com.peakoff.recommendation.domain.AlternativeStandard;
import com.peakoff.recommendation.domain.Alternatives;
import com.peakoff.recommendation.domain.Discovery;
import com.peakoff.recommendation.domain.PlaceOffStatus;

/**
 * 장소 교체 추천 응답.
 *
 * <p>후보 목록만 내려보내지 않는다. <b>빈 목록도 이유를 달고 나간다</b> — 왜 비었는지가
 * 사용자에게 매번 다른 소식이기 때문이다. 원래 자리가 이미 한적해서 비는 것과
 * 대신할 곳을 못 찾아서 비는 것은 정반대의 말이다.
 *
 * <p>날짜 대안 응답({@code DateAlternativeResponse})과 같은 모양이다 — 상태·임계값·목록.
 * 두 회피 경로(날짜·장소)가 같은 모양으로 답해야 화면이 같은 방식으로 말할 수 있다.
 *
 * @param status            왜 이런 목록이 나왔는가
 * @param statusMessage     그 이유를 사람이 읽는 문장. 화면이 그대로 띄운다.
 *                          추천이 있으면 {@code null}이다 — 목록 자체가 답이라 덧붙일 말이 없다
 * @param originQuietness   원래 장소의 그 날 한적도. 모르면 {@code null}.
 *                          후보의 절대 점수만 주면 "이게 지금보다 나은가"를 사용자가 암산해야 한다
 * @param minQuietnessGain  대안으로 권하기 위해 필요한 최소 개선폭.
 *                          <b>서버가 내려보낸다.</b> 화면에 숫자를 적어두면 분석 결과로 기준이
 *                          바뀔 때 한쪽만 고쳐져 설명과 실제가 어긋난다
 * @param alternatives      <b>뽑힌 순서 그대로의</b> 후보. 점수순이 아니다 —
 *                          상위 후보군에서 가중 무작위로 뽑고 다시 정렬하지 않는다.
 *                          같은 대안이 모두에게 반복 추천되면 그곳이 새로운 혼잡지가 되기 때문이다.
 *                          줄을 세워야 하면 화면이 <b>구간 단위까지만</b> 세운다
 * @param discovery         발견 슬롯(2+1). 없으면 {@code null}. <b>{@code alternatives}에 섞지 않는다</b> —
 *                          점수 자리가 빈 카드가 목록에 들어가면 "아직 점수가 안 온 추천"으로 읽힌다.
 *                          발견이 붙은 응답의 {@code alternatives}는 최대 2곳이다
 * @param recommendationId  이 답의 id. 화면이 카드로 자리를 바꾸면 {@code POST /api/events}에
 *                          그대로 돌려보낸다 — 관리자 통계가 노출과 수락을 이 값으로 잇는다(2026-09-16)
 */
public record AlternativesResponse(
		PlaceOffStatus status,
		String statusMessage,
		Integer originQuietness,
		int minQuietnessGain,
		List<AlternativeResponse> alternatives,
		DiscoveryResponse discovery,
		String recommendationId) {

	public static AlternativesResponse from(Alternatives alternatives, String recommendationId) {
		return new AlternativesResponse(
				alternatives.status(),
				alternatives.status().message(),
				alternatives.originQuietness(),
				AlternativeStandard.MIN_QUIETNESS_GAIN,
				alternatives.picked().stream().map(AlternativeResponse::from).toList(),
				alternatives.discovery() == null ? null : DiscoveryResponse.from(alternatives.discovery()),
				recommendationId);
	}

	/**
	 * 발견 카드. 한적도·추천도·등급이 <b>없다</b> — 예측이 없는 장소라 매길 값이 없다.
	 * {@link AlternativeResponse}와 일부러 다르게 생겼다. 같은 모양이면 화면이 빈 점수를 그리게 된다.
	 *
	 * @param place      장소
	 * @param distanceKm 원래 장소에서의 직선거리. 이 값 하나로 뽑았다
	 * @param reason     근거 문구(서버 생성)
	 * @param note       왜 점수가 없는지. 화면이 그대로 띄운다 — 점수 없는 카드를 설명 없이 내보내지 않는다
	 */
	public record DiscoveryResponse(PlaceResponse place, double distanceKm, String reason, String note) {

		static final String NOTE = "예상 혼잡 자료가 없는 곳이라 한적도는 매기지 못했어요.";

		static DiscoveryResponse from(Discovery discovery) {
			return new DiscoveryResponse(
					PlaceResponse.from(discovery.place()), discovery.distanceKm(), discovery.reason(), NOTE);
		}
	}
}
