package com.peakoff.chat.dto;

import com.peakoff.chat.domain.RegionCard;

/**
 * 챗봇 카드 한 장. 한 문장과, 이름 옆에 막대로만 그리는 비율 하나가 간다.
 *
 * @param region     슬러그. "이 지역에서 코스 발견하기"가 그대로 넘긴다
 * @param regionName 화면 이름
 * @param line       카드 한 문장. 말할 사실이 없으면 {@code null}
 * @param calmShare  물어본 기간 예측 중 붐비지 않는 관측의 비율(0~100). 화면은 <b>막대로만</b> 그리고
 *                   글자로 적지 않는다(2026-09-16). 자료가 없으면 {@code null}
 * @param calmObservations 막대의 분자. 게이지에 손을 올리면 "한적도 보통 이상 100/160"으로 보인다 — 왜 그 길이인지의 답
 * @param observations     막대의 분모(장소 × 날짜)
 * @param forecastPlaces   창 안에 예측이 있는 장소 수
 */
public record RegionCardResponse(
		String region,
		String regionName,
		String line,
		Integer calmShare,
		Integer calmObservations,
		Integer observations,
		int forecastPlaces) {

	public static RegionCardResponse from(RegionCard card) {
		return new RegionCardResponse(
				card.region().slug(),
				card.region().shortName(),
				card.line(),
				card.calmShare(),
				card.calmObservations(),
				card.observations(),
				card.forecastPlaces());
	}
}
