package com.peakoff.chat.dto;

import com.peakoff.chat.domain.RegionCard;

/**
 * 챗봇 카드 한 장. <b>숫자가 없다</b>(2026-09-15) — 사실 두 줄만 간다.
 *
 * @param region     슬러그. "이 지역에서 코스 발견하기"가 그대로 넘긴다
 * @param regionName 화면 이름
 * @param line       관심사 사실. 관심사가 없으면 {@code null}
 * @param scaleLine  방문 규모 사실. 방문 규모가 중앙값 아래인 지역만, 아니면 {@code null}
 */
public record RegionCardResponse(
		String region,
		String regionName,
		String line,
		String scaleLine) {

	public static RegionCardResponse from(RegionCard card) {
		return new RegionCardResponse(
				card.region().slug(),
				card.region().shortName(),
				card.line(),
				card.scaleLine());
	}
}
