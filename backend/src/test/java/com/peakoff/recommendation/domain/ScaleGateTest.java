package com.peakoff.recommendation.domain;

import static com.peakoff.recommendation.domain.ScaleGrade.LARGE;
import static com.peakoff.recommendation.domain.ScaleGrade.MEDIUM;
import static com.peakoff.recommendation.domain.ScaleGrade.SMALL;
import static com.peakoff.recommendation.domain.ScaleGrade.UNKNOWN;
import static org.assertj.core.api.Assertions.assertThat;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

class ScaleGateTest {

	@Test
	@DisplayName("소형 자리에 대형 후보 — 이것만 막는다")
	void blocksSmallToLarge() {
		assertThat(ScaleGate.blocks(SMALL, LARGE)).isTrue();
	}

	@Test
	@DisplayName("같거나 작은 규모로 가는 것은 전부 통과한다")
	void allowsSameOrSmaller() {
		assertThat(ScaleGate.blocks(SMALL, SMALL)).isFalse();
		assertThat(ScaleGate.blocks(MEDIUM, MEDIUM)).isFalse();
		assertThat(ScaleGate.blocks(LARGE, LARGE)).isFalse();
		assertThat(ScaleGate.blocks(MEDIUM, SMALL)).isFalse();
		assertThat(ScaleGate.blocks(LARGE, SMALL)).isFalse();
		assertThat(ScaleGate.blocks(LARGE, MEDIUM)).isFalse();
	}

	/**
	 * 한 칸 위로 가는 것은 막지 않는다. 전부 막는 안(B)도 쟀지만 후보의 14%가 빠져,
	 * 과제가 겨누는 "명백한 역전" 한 칸만 막기로 했다(2026-09-14).
	 */
	@Test
	@DisplayName("한 단계 위(소형→중형 · 중형→대형)는 통과한다")
	void allowsOneStepUp() {
		assertThat(ScaleGate.blocks(SMALL, MEDIUM)).isFalse();
		assertThat(ScaleGate.blocks(MEDIUM, LARGE)).isFalse();
	}

	/**
	 * 미상을 소형으로 두면 자료가 없다는 이유로 대형 후보를 막게 된다.
	 * 서귀포 실측에서 미상에 산방산 같은 큰 곳이 섞여 있었다 — 판단을 보류한다.
	 */
	@Test
	@DisplayName("어느 쪽이든 미상이면 판단을 보류하고 통과시킨다")
	void passesWhenEitherUnknown() {
		assertThat(ScaleGate.blocks(UNKNOWN, LARGE)).isFalse();
		assertThat(ScaleGate.blocks(SMALL, UNKNOWN)).isFalse();
		assertThat(ScaleGate.blocks(UNKNOWN, UNKNOWN)).isFalse();
	}
}
