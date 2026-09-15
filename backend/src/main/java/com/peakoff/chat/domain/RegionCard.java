package com.peakoff.chat.domain;

import java.util.Objects;

import com.peakoff.place.domain.SupportedRegion;

/**
 * 챗봇 카드 한 장. <b>숫자가 없다</b>(2026-09-15) — {@link CardLineTemplate} 참고.
 *
 * @param region     어느 지역
 * @param line       관심사 사실 한 줄. 관심사가 없으면 {@code null}
 * @param lineSource {@code line}을 누가 썼나. {@code line}이 없으면 {@code null}
 * @param scaleLine  방문 규모 사실 한 줄. 방문 규모가 중앙값 아래인 지역만, 아니면 {@code null}
 */
public record RegionCard(
		SupportedRegion region,
		String line,
		CardLineSource lineSource,
		String scaleLine) {

	public RegionCard {
		Objects.requireNonNull(region, "지역은 필수입니다.");
		if ((line == null) != (lineSource == null)) {
			throw new IllegalArgumentException("카드 문장과 그 출처는 함께 있거나 함께 없어야 합니다.");
		}
	}
}
