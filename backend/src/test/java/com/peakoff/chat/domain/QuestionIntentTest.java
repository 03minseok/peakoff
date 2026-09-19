package com.peakoff.chat.domain;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 의도의 불변식.
 *
 * <p>특히 <b>"관련 없음"과 "관심사 없음"이 다르다</b>는 것을 잠근다. 둘을 뭉치면
 * "어디가 한산해요?"가 거절당하는데, 하필 이 서비스가 가장 잘 답할 수 있는 질문이다.
 *
 * <p>시점도 마찬가지로 <b>없는 것과 0이 다르다.</b> 시점이 안 드러난 질문을 "오늘"로 읽으면
 * 창과 견주는 판정이 엉뚱한 자리에서 돈다.
 */
class QuestionIntentTest {

	@Test
	@DisplayName("관심사 없는 여행 질문은 답할 수 있는 질문이다")
	void noInterestIsStillAnswerable() {
		QuestionIntent intent = QuestionIntent.of(Interest.NONE);

		assertThat(intent.relevant()).isTrue();
		assertThat(intent.interest()).isEqualTo(Interest.NONE);
		assertThat(intent.horizonDays()).isNull();
	}

	@Test
	@DisplayName("관련 없는 질문에는 관심사가 남지 않는다 — 남기면 뒷단이 그걸 보고 움직인다")
	void offTopicCarriesNoInterest() {
		QuestionIntent intent = new QuestionIntent(
				false, Interest.FOOD, 60,
				new AskedPeriod(AskedPeriod.Anchor.WEEK, 0, AskedPeriod.Part.WEEKEND, null, null));

		assertThat(intent.interest()).isEqualTo(Interest.NONE);
		assertThat(intent.horizonDays()).isNull();
		// 답하지 않을 질문의 기간도 남기지 않는다. 남기면 뒷단이 그걸 보고 창을 옮긴다.
		assertThat(intent.period()).isEqualTo(AskedPeriod.NONE);
		assertThat(QuestionIntent.OFF_TOPIC.relevant()).isFalse();
	}

	@Test
	@DisplayName("관심사가 비어 오면 관심사 없음으로 읽는다 — 모델이 칸을 비울 수 있다")
	void nullInterestBecomesNone() {
		assertThat(new QuestionIntent(true, null, null, null).interest()).isEqualTo(Interest.NONE);
	}

	@Test
	@DisplayName("지난 시점을 가리키면 시점이 없는 것으로 읽는다 — 과거 예측은 애초에 없다")
	void pastHorizonIsDropped() {
		assertThat(new QuestionIntent(true, Interest.NONE, -7, null).horizonDays()).isNull();
	}

	/*
	 * ■ 가릴 수 없는 조건 (2026-09-20)
	 * 카드를 낼지 말지가 여기서 갈린다 — 조건만 실린 질문에 지역을 붙이면 그 조건에 맞춰 고른 답으로 읽힌다.
	 */

	@Test
	@DisplayName("가릴 수 없는 조건만 실린 질문은 카드 없이 물러난다 — 여자친구랑 가기 좋은 곳")
	void conditionOnlyQuestionGetsNoCards() {
		QuestionIntent intent = new QuestionIntent(
				true, Interest.NONE, null, AskedPeriod.NONE, AskedCondition.COMPANION);

		assertThat(intent.isOnlyUnsupported()).isTrue();
		assertThat(intent.condition().notice()).contains("누구와 가는지").contains("물어봐 주시겠어요");
	}

	@Test
	@DisplayName("관심사가 함께 읽혔으면 답할 수 있는 질문이다 — 여자친구랑 바다")
	void conditionWithInterestIsAnswerable() {
		QuestionIntent intent = new QuestionIntent(
				true, Interest.WATER, null, AskedPeriod.NONE, AskedCondition.COMPANION);

		assertThat(intent.isOnlyUnsupported()).isFalse();
		assertThat(intent.condition().caveat()).isNotBlank();
	}

	@Test
	@DisplayName("기간이 함께 읽혔어도 답할 수 있는 질문이다 — 부모님이랑 다음 주말")
	void conditionWithPeriodIsAnswerable() {
		AskedPeriod nextWeekend = new AskedPeriod(
				AskedPeriod.Anchor.WEEK, 1, AskedPeriod.Part.WEEKEND, null, null);
		QuestionIntent intent = new QuestionIntent(
				true, Interest.NONE, null, nextWeekend, AskedCondition.COMPANION);

		assertThat(intent.isOnlyUnsupported()).isFalse();
	}

	@Test
	@DisplayName("조건이 없는 보통의 질문은 예전과 똑같이 답한다")
	void plainQuestionIsUntouched() {
		QuestionIntent intent = QuestionIntent.of(Interest.NONE);

		assertThat(intent.condition()).isEqualTo(AskedCondition.NONE);
		assertThat(intent.isOnlyUnsupported()).isFalse();
		assertThat(intent.condition().notice()).isNull();
		assertThat(intent.condition().caveat()).isNull();
	}

	@Test
	@DisplayName("관련 없는 질문에는 조건도 남지 않는다")
	void offTopicDropsCondition() {
		QuestionIntent intent = new QuestionIntent(
				false, Interest.NONE, null, AskedPeriod.NONE, AskedCondition.FACILITY);

		assertThat(intent.condition()).isEqualTo(AskedCondition.NONE);
		assertThat(intent.isOnlyUnsupported()).isFalse();
	}

	@Test
	@DisplayName("모델이 목록에 없는 조건을 지어내면 없는 것으로 읽는다")
	void unknownConditionFallsBackToNone() {
		assertThat(AskedCondition.of("ROMANTIC_VIBES")).isEqualTo(AskedCondition.NONE);
		assertThat(AskedCondition.of(null)).isEqualTo(AskedCondition.NONE);
		assertThat(AskedCondition.of(" companion ")).isEqualTo(AskedCondition.COMPANION);
	}

	@Test
	@DisplayName("가릴 수 없는 조건은 저마다 할 말을 갖고, 어느 것도 한적하다고 말하지 않는다")
	void everyConditionSpeaksWithoutClaimingQuietness() {
		for (AskedCondition condition : AskedCondition.values()) {
			if (condition == AskedCondition.NONE) {
				continue;
			}
			assertThat(condition.notice()).as(condition.name()).isNotBlank();
			assertThat(condition.caveat()).as(condition.name()).isNotBlank();
			// 카드를 내지 않는 답이다. 지역이 어떻다는 말이 섞이면 계산하지 않은 것을 말하게 된다
			assertThat(condition.notice()).as(condition.name()).doesNotContain("골라봤");
		}
	}
}
