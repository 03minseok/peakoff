package com.peakoff.chat.domain;

import java.util.Objects;

import com.peakoff.place.domain.SupportedRegion;

/**
 * 챗봇 카드 한 장. 글자로 적는 숫자는 없다(2026-09-15) — {@link CardLineTemplate} 참고.
 * 붐비지 않음 비율은 <b>막대로만</b> 그린다(2026-09-16, 사용자 결정) — 값은 실어 보내되 화면이 숫자로 적지 않는다.
 *
 * @param region    어느 지역
 * @param line      카드 한 문장 — "가평은 바닷가·물가 명소가 많고, 이때 한적한 편이에요". 말할 사실이 없으면 {@code null}
 * @param calmShare 물어본 기간 예측 중 붐비지 않는(한적도 35 이상) 관측의 비율(0~100). 화면의 막대와
 *                  문장의 한적 절이 쓴다. 자료가 없으면 {@code null}
 * @param calmObservations 그 비율의 분자(붐비지 않는 관측 수). 게이지에 손을 올리면 "100/160"으로 보인다(2026-09-16)
 * @param observations     분모(장소 × 날짜 관측 수)
 * @param forecastPlaces   창 안에 예측이 있는 장소 수 — 분모가 며칠치인지 읽히게 함께 보인다
 */
public record RegionCard(
		SupportedRegion region,
		String line,
		Integer calmShare,
		Integer calmObservations,
		Integer observations,
		int forecastPlaces) {

	public RegionCard {
		Objects.requireNonNull(region, "지역은 필수입니다.");
	}
}
