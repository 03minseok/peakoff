package com.peakoff.recommendation.domain;

import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.List;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import com.peakoff.place.domain.Place;
import com.peakoff.place.domain.PlaceCategory;

class AlternativeTest {

	private static final Place PLACE =
			new Place("mock-1", "오릉", 35.8281, 129.2103, new PlaceCategory("MOCK-TOURIST", "관광지"), null);

	private static final List<ScoreFactor> FACTORS =
			List.of(new ScoreFactor("한적도", 80, 100, "예상 혼잡 낮음"));

	private static final CandidateSource SOURCE = CandidateSource.REGIONAL_FALLBACK;

	@Test
	@DisplayName("한적도·추천도는 0~100을 벗어날 수 없다")
	void rejectsScoreOutOfRange() {
		assertThatThrownBy(() -> new Alternative(PLACE, 101, 50, FACTORS, "근거", SOURCE))
				.isInstanceOf(IllegalArgumentException.class)
				.hasMessageContaining("한적도");

		assertThatThrownBy(() -> new Alternative(PLACE, 50, -1, FACTORS, "근거", SOURCE))
				.isInstanceOf(IllegalArgumentException.class)
				.hasMessageContaining("추천도");
	}

	@Test
	@DisplayName("근거 없는 대안지는 아예 만들 수 없다 — 추천에는 항상 이유가 붙는다")
	void rejectsAlternativeWithoutReason() {
		assertThatThrownBy(() -> new Alternative(PLACE, 50, 50, FACTORS, "   ", SOURCE))
				.isInstanceOf(IllegalArgumentException.class)
				.hasMessageContaining("추천 근거");
	}

	@Test
	@DisplayName("추천도 구성 내역이 없으면 만들 수 없다 — 점수만 있고 설명이 없는 추천은 두지 않는다")
	void rejectsAlternativeWithoutFactors() {
		assertThatThrownBy(() -> new Alternative(PLACE, 50, 50, List.of(), "근거", SOURCE))
				.isInstanceOf(IllegalArgumentException.class)
				.hasMessageContaining("설명할 항목");
	}

	/** 출처가 없으면 관리자 통계가 출처별 수락률을 셀 수 없다. 문구만 있는 대안은 두지 않는다 */
	@Test
	@DisplayName("출처 없는 대안지는 만들 수 없다")
	void rejectsAlternativeWithoutSource() {
		assertThatThrownBy(() -> new Alternative(PLACE, 50, 50, FACTORS, "근거", null))
				.isInstanceOf(NullPointerException.class)
				.hasMessageContaining("출처");
	}
}
