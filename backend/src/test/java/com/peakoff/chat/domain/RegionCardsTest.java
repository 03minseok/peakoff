package com.peakoff.chat.domain;

import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import com.peakoff.place.domain.SupportedRegion;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 카드가 만들어지는 규칙을 잠근다. 문장은 서버 템플릿이 전담하고(2026-09-16, LLM ② 제거),
 * 사실 두 가지(관심사 · 한적 여부)와 카드 자리에서만 나온다.
 */
class RegionCardsTest {

	private static RegionProfile profile(SupportedRegion region, int calmShare, double foodShare) {
		return new RegionProfile(region, Map.of(Interest.FOOD, foodShare), calmShare, 94);
	}

	/** 붐비는 관측이 과반인 셋(붐비지 않음 < 50). 한적 절이 붙지 않는 쪽. */
	private List<RegionProfile> crowded() {
		return List.of(
				profile(SupportedRegion.TONGYEONG, 45, 0.349),
				profile(SupportedRegion.YEOSU, 41, 0.449),
				profile(SupportedRegion.JEJU, 33, 0.345));
	}

	@Test
	@DisplayName("관심사가 있으면 관심사 절이 서고, 2번 카드는 어순만 다르다")
	void interestLineWithPositionVariant() {
		List<RegionCard> cards = RegionCards.of(Interest.FOOD, crowded());

		assertThat(cards).hasSize(3);
		assertThat(cards).extracting(RegionCard::line)
				.containsExactly("통영은 음식점이 많아요", "여수는 음식점이 많은 편이에요", "제주시는 음식점이 많아요");
		assertThat(RegionCards.of(Interest.WATER, crowded()).get(0).line()).isEqualTo("통영은 바닷가·물가 명소가 많아요");
	}

	@Test
	@DisplayName("관심사도 한적 절도 없으면 줄을 지어 채우지 않는다")
	void noFactsNoLine() {
		List<RegionCard> cards = RegionCards.of(Interest.NONE, crowded());

		assertThat(cards).allSatisfy(card -> assertThat(card.line()).isNull());
	}

	/** 카드는 한 문장이다. 한적 절은 그 기간 붐비지 않는 관측이 과반일 때만 붙는다(2026-09-16). */
	@Test
	@DisplayName("붐비지 않는 관측이 과반이면 관심사 절 뒤에 한적 절을 잇고, 아니면 관심사 절만 선다")
	void appendsCalmClauseOnlyWhenMostlyCalm() {
		List<RegionProfile> two = List.of(profile(SupportedRegion.TAEAN, 62, 0.4), profile(SupportedRegion.JEJU, 41, 0.4));
		List<RegionCard> cards = RegionCards.of(Interest.WATER, two);

		assertThat(lineOf(cards, SupportedRegion.TAEAN)).isEqualTo("태안은 바닷가·물가 명소가 많고, 이때 한적한 편이에요");
		assertThat(lineOf(cards, SupportedRegion.JEJU)).isEqualTo("제주시는 바닷가·물가 명소가 많은 편이에요");

		// 관심사가 없으면 한적 절만, 그것도 없으면 아무 줄도 없다
		List<RegionCard> plain = RegionCards.of(Interest.NONE, two);
		assertThat(lineOf(plain, SupportedRegion.TAEAN)).isEqualTo("태안은 이때 한적한 편이에요");
		assertThat(lineOf(plain, SupportedRegion.JEJU)).isNull();

		// 문장은 자료 사정을 말하지 않는다
		assertThat(lineOf(cards, SupportedRegion.TAEAN)).doesNotContain("월").doesNotContain("방문").doesNotContain("%");
	}

	/** 한 답의 두 카드가 글자까지 같으면 밋밋하다. 사실은 같되 자리로 어순을 바꾼다 — 무작위가 아니다. */
	@Test
	@DisplayName("두 카드는 같은 사실을 다른 어순으로 적는다")
	void secondCardSwapsWordOrder() {
		List<RegionProfile> two = List.of(profile(SupportedRegion.TAEAN, 62, 0.4), profile(SupportedRegion.TONGYEONG, 60, 0.4));

		assertThat(RegionCards.of(Interest.WATER, two)).extracting(RegionCard::line).containsExactly(
				"태안은 바닷가·물가 명소가 많고, 이때 한적한 편이에요",
				"통영은 이때 한적한 편이고, 바닷가·물가 명소도 많아요");
		assertThat(RegionCards.of(Interest.NONE, two)).extracting(RegionCard::line).containsExactly(
				"태안은 이때 한적한 편이에요",
				"통영은 이때 붐비는 날이 적은 편이에요");
		// 같은 입력이면 같은 문장 — 자리로 정하지 무작위가 아니다
		assertThat(RegionCards.of(Interest.WATER, two)).isEqualTo(RegionCards.of(Interest.WATER, two));
	}

	@Test
	@DisplayName("조사가 받침을 따른다 — 가평은·제주시는 · 음식점이·명소가")
	void particlesFollowFinalConsonant() {
		assertThat(CardLineTemplate.line(SupportedRegion.GAPYEONG, Interest.FOOD, false, 0)).isEqualTo("가평은 음식점이 많아요");
		assertThat(CardLineTemplate.line(SupportedRegion.JEJU, Interest.CULTURE, false, 0)).isEqualTo("제주시는 문화 명소가 많아요");
		assertThat(CardLineTemplate.line(SupportedRegion.GAPYEONG, Interest.HISTORY, true, 1)).isEqualTo("가평은 이때 한적한 편이고, 역사 유적도 많아요");
		assertThat(CardLineTemplate.line(SupportedRegion.GAPYEONG, Interest.NONE, true, 0)).isEqualTo("가평은 이때 한적한 편이에요");
	}

	@Test
	@DisplayName("카드 순서는 뽑힌 순서 그대로다")
	void keepsIncomingOrder() {
		List<RegionCard> cards = RegionCards.of(Interest.FOOD, crowded());

		assertThat(cards).extracting(card -> card.region().shortName()).containsExactly("통영", "여수", "제주시");
	}

	private static String lineOf(List<RegionCard> cards, SupportedRegion region) {
		return cards.stream().filter(card -> card.region() == region).findFirst().orElseThrow().line();
	}
}
