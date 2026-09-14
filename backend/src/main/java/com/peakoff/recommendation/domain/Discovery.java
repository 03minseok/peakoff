package com.peakoff.recommendation.domain;

import java.util.Objects;

import com.peakoff.place.domain.Place;

/**
 * 발견 슬롯에 오른 장소. <b>대안({@link Alternative})이 아니다.</b>
 *
 * <p>한적도도 추천도도 없다 — 이 장소는 공사가 집중률을 예측하지 않는 곳이라 매길 값이 없다.
 * 없는 값을 0이나 평균으로 채우면 카드가 "매우 붐빔"이나 "보통"으로 거짓말을 한다.
 * 그래서 타입 자체를 갈라, 점수 자리가 있는 카드와 섞이지 못하게 한다.
 *
 * <p>화면 문구 제약: "한적한·덜 붐비는·사람 적은"을 쓰지 않는다. 예측이 없고,
 * 후보 자격에 쓴 검색량은 방문 수가 아니다. 말할 수 있는 것은 "가깝고, 잘 알려지지 않은 곳"까지다.
 *
 * @param place      장소
 * @param distanceKm 원래 장소에서의 직선거리. 이 값 하나로 뽑았다(근접도 가중 무작위)
 * @param reason     근거 문구. 서버가 만든다 — 화면이 지어내면 계산하지 않은 것을 말하게 된다
 */
public record Discovery(Place place, double distanceKm, String reason) {

	public Discovery {
		Objects.requireNonNull(place, "발견 장소는 필수입니다.");
		if (distanceKm < 0 || Double.isNaN(distanceKm)) {
			throw new IllegalArgumentException("거리는 0 이상이어야 합니다. 입력값: " + distanceKm);
		}
		if (reason == null || reason.isBlank()) {
			throw new IllegalArgumentException("발견 근거 문구는 필수입니다.");
		}
	}
}
