package com.peakoff.chat.dto;

import com.peakoff.chat.domain.RegionCard;

/**
 * 챗봇 카드 한 장. 사실 두 줄과, 이름 옆에 막대로만 그리는 비율 하나가 간다.
 *
 * @param region     슬러그. "이 지역에서 코스 발견하기"가 그대로 넘긴다
 * @param regionName 화면 이름
 * @param line       관심사 사실. 관심사가 없으면 {@code null}
 * @param scaleLine  방문 규모 사실. 방문 규모가 중앙값 아래인 지역만, 아니면 {@code null}
 * @param calmShare  물어본 기간 예측 중 붐비지 않는 관측의 비율(0~100). 화면은 <b>막대로만</b> 그리고
 *                   숫자로 적지 않는다(2026-09-16). 자료가 없으면 {@code null}
 */
public record RegionCardResponse(
		String region,
		String regionName,
		String line,
		String scaleLine,
		Integer calmShare) {

	public static RegionCardResponse from(RegionCard card) {
		return new RegionCardResponse(
				card.region().slug(),
				card.region().shortName(),
				card.line(),
				card.scaleLine(),
				card.calmShare());
	}
}
