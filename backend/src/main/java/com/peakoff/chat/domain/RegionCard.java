package com.peakoff.chat.domain;

import java.util.Objects;

import com.peakoff.place.domain.SupportedRegion;

/**
 * 챗봇 카드 한 장. 글자로 적는 숫자는 없다(2026-09-15) — {@link CardLineTemplate} 참고.
 * 붐비지 않음 비율은 <b>막대로만</b> 그린다(2026-09-16, 사용자 결정) — 값은 실어 보내되 화면이 숫자로 적지 않는다.
 *
 * @param region     어느 지역
 * @param line       관심사 사실 한 줄. 관심사가 없으면 {@code null}
 * @param lineSource {@code line}을 누가 썼나. {@code line}이 없으면 {@code null}
 * @param scaleLine  방문 규모 사실 한 줄. 방문 규모가 중앙값 아래인 지역만, 아니면 {@code null}
 * @param calmShare  물어본 기간 예측 중 붐비지 않는(한적도 35 이상) 관측의 비율(0~100). 화면의 막대가 쓴다.
 *                   자료가 없으면 {@code null} — 문장만 다시 쓰는 경로({@code lines})에서도 비어 있다
 */
public record RegionCard(
		SupportedRegion region,
		String line,
		CardLineSource lineSource,
		String scaleLine,
		Integer calmShare) {

	public RegionCard {
		Objects.requireNonNull(region, "지역은 필수입니다.");
		if ((line == null) != (lineSource == null)) {
			throw new IllegalArgumentException("카드 문장과 그 출처는 함께 있거나 함께 없어야 합니다.");
		}
	}
}
