package com.peakoff.course.domain;

import java.util.Optional;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import com.peakoff.congestion.domain.SeasonSwing;
import com.peakoff.recommendation.domain.ScaleGrade;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 보조 문구가 붙는 조건 — <b>대형 · 진폭 큼 · 그날 배지가 붐빔 아님</b>, 셋 다여야 한다.
 *
 * <p>여기서 잠그는 것은 <b>조건이 느슨해지지 않는가</b>다. 미상을 대형처럼 다루거나(표 밖 장소 313곳에
 * 없는 말이 붙는다) 붐빔인 날에도 붙이면(같은 말을 두 번 한다) 조용히 어긋난다 —
 * 화면에는 회색 한 줄이라 눈으로는 알기 어렵다.
 */
class PeakSeasonNoticeTest {

	/** 평소 30 · 최성수기 95 — 진폭이 큰 곳. */
	private static final Optional<SeasonSwing> SWINGS = Optional.of(new SeasonSwing(95, 30));

	/** 늘 붐비는 곳. 진폭 판정에서 떨어진다. */
	private static final Optional<SeasonSwing> FLAT = Optional.of(new SeasonSwing(95, 90));

	@Test
	@DisplayName("대형이고 진폭이 크고 그날 한적하면 붙는다 — 이 줄이 필요한 자리다")
	void attachesWhenLargeAndSwingingAndQuiet() {
		assertThat(PeakSeasonNotice.of(ScaleGrade.LARGE, SWINGS, 79))
				.contains(PeakSeasonNotice.MESSAGE);
	}

	@Test
	@DisplayName("보통 배지에도 붙는다 — 한적해 보이는 자리가 한적 배지만은 아니다")
	void attachesOnModerate() {
		assertThat(PeakSeasonNotice.of(ScaleGrade.LARGE, SWINGS, 35)).isPresent();
		assertThat(PeakSeasonNotice.of(ScaleGrade.LARGE, SWINGS, 64)).isPresent();
	}

	@Test
	@DisplayName("그날 배지가 붐빔이면 붙지 않는다 — 배지가 이미 같은 말을 하고 있다")
	void silentOnCrowdedDay() {
		assertThat(PeakSeasonNotice.of(ScaleGrade.LARGE, SWINGS, 34)).isEmpty();
		assertThat(PeakSeasonNotice.of(ScaleGrade.LARGE, SWINGS, 5)).isEmpty();
	}

	@Test
	@DisplayName("규모 미상에는 붙지 않는다 — 표 밖 장소 32%가 여기 해당한다. 이 장치의 가장 큰 구멍")
	void silentWhenScaleUnknown() {
		assertThat(PeakSeasonNotice.of(ScaleGrade.UNKNOWN, SWINGS, 79)).isEmpty();
	}

	@Test
	@DisplayName("중형·소형에는 붙지 않는다 — 작은 곳의 진폭을 사람 수로 옮겨 말할 근거가 없다")
	void silentBelowLarge() {
		assertThat(PeakSeasonNotice.of(ScaleGrade.MEDIUM, SWINGS, 79)).isEmpty();
		assertThat(PeakSeasonNotice.of(ScaleGrade.SMALL, SWINGS, 79)).isEmpty();
	}

	@Test
	@DisplayName("진폭이 크지 않으면 붙지 않는다 — 대형이라는 이유만으로 붙이지 않는다")
	void silentWithoutSwing() {
		assertThat(PeakSeasonNotice.of(ScaleGrade.LARGE, FLAT, 79)).isEmpty();
	}

	@Test
	@DisplayName("진폭을 재지 못했으면 붙지 않는다 — 모르면 말하지 않는다")
	void silentWhenSwingUnknown() {
		assertThat(PeakSeasonNotice.of(ScaleGrade.LARGE, Optional.empty(), 79)).isEmpty();
	}

	@Test
	@DisplayName("문구는 인원을 세지 않고 '지금'을 말하지 않는다")
	void messageClaimsOnlyWhatWeMeasured() {
		assertThat(PeakSeasonNotice.MESSAGE)
				.doesNotContain("지금", "실시간", "오늘", "방문객", "관광객", "인파", "사람");
	}
}
