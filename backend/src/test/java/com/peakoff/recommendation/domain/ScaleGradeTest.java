package com.peakoff.recommendation.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

class ScaleGradeTest {

	@Test
	@DisplayName("등급표의 숫자 0~3이 값으로 바뀐다")
	void mapsCodes() {
		assertThat(ScaleGrade.of(0)).isEqualTo(ScaleGrade.UNKNOWN);
		assertThat(ScaleGrade.of(1)).isEqualTo(ScaleGrade.SMALL);
		assertThat(ScaleGrade.of(2)).isEqualTo(ScaleGrade.MEDIUM);
		assertThat(ScaleGrade.of(3)).isEqualTo(ScaleGrade.LARGE);
	}

	@Test
	@DisplayName("범위 밖 숫자는 미상으로 뭉개지 않고 예외다 — 표가 깨졌다는 신호")
	void rejectsUnknownCodes() {
		assertThatThrownBy(() -> ScaleGrade.of(4)).isInstanceOf(IllegalArgumentException.class);
		assertThatThrownBy(() -> ScaleGrade.of(-1)).isInstanceOf(IllegalArgumentException.class);
	}

	@Test
	@DisplayName("미상만 '모르는' 등급이다")
	void onlyUnknownIsUnknown() {
		assertThat(ScaleGrade.UNKNOWN.isKnown()).isFalse();
		assertThat(ScaleGrade.SMALL.isKnown()).isTrue();
		assertThat(ScaleGrade.LARGE.isKnown()).isTrue();
	}
}
