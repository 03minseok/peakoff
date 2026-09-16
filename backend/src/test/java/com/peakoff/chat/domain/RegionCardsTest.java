package com.peakoff.chat.domain;

import java.util.List;
import java.util.Map;
import java.util.Set;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import com.peakoff.place.domain.SupportedRegion;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 카드가 만들어지는 규칙을 잠근다. 카드에는 숫자가 없고 <b>확인한 사실 두 줄</b>만 선다(2026-09-15).
 */
class RegionCardsTest {

	private static RegionProfile profile(SupportedRegion region, int calmShare, double foodShare) {
		return new RegionProfile(region, Map.of(Interest.FOOD, foodShare), calmShare, 94);
	}

	/**
	 * 붐비는 관측이 과반인 셋(붐비지 않음 < 50). 한적 절이 붙지 않는 쪽이라 관심사 절·모델 문장 규칙만 남는다 —
	 * 한적 절이 붙는 쪽은 {@link #appendsCalmClauseOnlyWhenMostlyCalm}가 따로 본다.
	 */
	private List<RegionProfile> picked() {
		return List.of(
				profile(SupportedRegion.TONGYEONG, 45, 0.349),
				profile(SupportedRegion.YEOSU, 41, 0.449),
				profile(SupportedRegion.JEJU, 33, 0.345));
	}

	@Test
	@DisplayName("관심사가 있으면 LLM이 없어도 관심사 줄이 선다")
	void templateInterestLineWithoutLlm() {
		List<RegionCard> cards = RegionCards.of(Interest.FOOD, picked(), Map.of());

		assertThat(cards).hasSize(3);
		assertThat(cards).allSatisfy(card -> {
			assertThat(card.line()).isEqualTo("음식점이 많아요");
			assertThat(card.lineSource()).isEqualTo(CardLineSource.TEMPLATE);
		});
		assertThat(RegionCards.of(Interest.WATER, picked(), Map.of()))
				.extracting(RegionCard::line).containsOnly("바닷가·물가 명소가 많아요");
	}

	@Test
	@DisplayName("관심사가 없으면 관심사 줄을 지어 채우지 않는다")
	void noInterestNoLine() {
		List<RegionCard> cards = RegionCards.of(Interest.NONE, picked(), Map.of());

		assertThat(cards).allSatisfy(card -> {
			assertThat(card.line()).isNull();
			assertThat(card.lineSource()).isNull();
		});
	}

	/** 카드는 한 문장이다. 한적 절은 그 기간 붐비지 않는 관측이 과반일 때만 붙는다(2026-09-16). */
	@Test
	@DisplayName("붐비지 않는 관측이 과반이면 관심사 절 뒤에 한적 절을 잇고, 아니면 관심사 절만 선다")
	void appendsCalmClauseOnlyWhenMostlyCalm() {
		List<RegionProfile> two = List.of(profile(SupportedRegion.TAEAN, 62, 0.4), profile(SupportedRegion.JEJU, 41, 0.4));
		List<RegionCard> cards = RegionCards.of(Interest.WATER, two, Map.of());

		assertThat(lineOf(cards, SupportedRegion.TAEAN)).isEqualTo("바닷가·물가 명소가 많고, 한적한 편이에요");
		assertThat(lineOf(cards, SupportedRegion.JEJU)).isEqualTo("바닷가·물가 명소가 많아요");
		assertThat(cards).allSatisfy(card -> assertThat(card.lineSource()).isEqualTo(CardLineSource.TEMPLATE));

		// 관심사가 없으면 한적 절만, 그것도 없으면 아무 줄도 없다
		List<RegionCard> plain = RegionCards.of(Interest.NONE, two, Map.of());
		assertThat(lineOf(plain, SupportedRegion.TAEAN)).isEqualTo("한적한 편이에요");
		assertThat(lineOf(plain, SupportedRegion.JEJU)).isNull();

		// 문장은 자료 사정을 말하지 않는다
		assertThat(lineOf(cards, SupportedRegion.TAEAN)).doesNotContain("월").doesNotContain("방문").doesNotContain("%");
	}

	/** 한적 절이 붙는 지역에는 모델 문장을 쓰지 않는다 — 모델은 혼잡 정보를 받지 않아 그 절을 쓸 수 없다. */
	@Test
	@DisplayName("한적 절이 붙는 지역은 모델 문장 대신 템플릿 한 문장이다")
	void calmRegionsIgnoreLlmLine() {
		List<RegionProfile> two = List.of(profile(SupportedRegion.TAEAN, 62, 0.4), profile(SupportedRegion.JEJU, 41, 0.4));
		Map<SupportedRegion, String> written = Map.of(
				SupportedRegion.TAEAN, "태안은 바닷가 명소가 많은 편이에요",
				SupportedRegion.JEJU, "제주시는 바닷가 명소가 많은 편이에요");
		List<RegionCard> cards = RegionCards.of(Interest.WATER, two, written);

		assertThat(lineOf(cards, SupportedRegion.TAEAN)).isEqualTo("바닷가·물가 명소가 많고, 한적한 편이에요");
		assertThat(sourceOf(cards, SupportedRegion.TAEAN)).isEqualTo(CardLineSource.TEMPLATE);
		assertThat(lineOf(cards, SupportedRegion.JEJU)).isEqualTo("제주시는 바닷가 명소가 많은 편이에요");
		assertThat(sourceOf(cards, SupportedRegion.JEJU)).isEqualTo(CardLineSource.LLM);
	}

	@Test
	@DisplayName("쓸 만한 LLM 문장은 템플릿을 덮는다")
	void usableLlmLinesWin() {
		Map<SupportedRegion, String> written = Map.of(SupportedRegion.TONGYEONG, "맛집이 몰려 있는 편이에요");

		List<RegionCard> cards = RegionCards.of(Interest.FOOD, picked(), written);

		assertThat(lineOf(cards, SupportedRegion.TONGYEONG)).isEqualTo("맛집이 몰려 있는 편이에요");
		assertThat(sourceOf(cards, SupportedRegion.TONGYEONG)).isEqualTo(CardLineSource.LLM);
		assertThat(sourceOf(cards, SupportedRegion.YEOSU)).isEqualTo(CardLineSource.TEMPLATE);
	}

	/** 관심사 문장에는 혼잡 정보를 넘기지 않으므로, 혼잡을 말하면 지어낸 것이다(2026-09-15). */
	@Test
	@DisplayName("혼잡을 주장하는 문장은 버린다 — 이 문장에는 혼잡 정보를 넘기지 않았다")
	void rejectsCongestionClaims() {
		assertThat(RegionCards.isUsable("한산한 편이에요", SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable("평소보다 한적한 곳이 많은 편이에요", SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable("붐비지 않는 바닷가예요", SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable("여유롭게 둘러보기 좋아요", SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable("사람이 적은 바닷가예요", SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable("다른 지역보다 명소가 많아요", SupportedRegion.TONGYEONG)).isFalse();
	}

	@Test
	@DisplayName("다른 지역을 말하는 문장은 버린다")
	void rejectsLinesNamingOtherRegions() {
		assertThat(RegionCards.isUsable("제주시처럼 명소가 많아요", SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable("서귀포 쪽 명소가 많아요", SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable("가평 근처예요", SupportedRegion.TONGYEONG)).isFalse();
	}

	@Test
	@DisplayName("자기 지역 이름은 허용한다")
	void allowsItsOwnName() {
		assertThat(RegionCards.isUsable("통영은 음식점이 많아요", SupportedRegion.TONGYEONG)).isTrue();
	}

	@Test
	@DisplayName("숫자가 든 문장은 버린다 — 넘긴 적 없는 숫자는 지어낸 것이다")
	void rejectsLinesWithNumbers() {
		assertThat(RegionCards.isUsable("맛집이 200곳 넘어요", SupportedRegion.TONGYEONG)).isFalse();
	}

	@Test
	@DisplayName("시점을 주장하는 문장은 버린다 — 우리가 아는 것은 창 안의 예측뿐이다")
	void rejectsLinesClaimingTheMoment() {
		assertThat(RegionCards.isUsable("지금 음식점이 많아요", SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable("현재 명소가 많아요", SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable("오늘 가기 좋아요", SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable("이번 주에 가기 좋아요", SupportedRegion.TONGYEONG)).isFalse();
	}

	@Test
	@DisplayName("사람 수를 말하는 문장은 버린다 — 방문 규모는 서버 템플릿만 말한다")
	void rejectsLinesInventingCounts() {
		assertThat(RegionCards.isUsable("방문객이 많은 편이에요", SupportedRegion.JEJU)).isFalse();
		assertThat(RegionCards.isUsable("관광객이 몰려요", SupportedRegion.JEJU)).isFalse();
		assertThat(RegionCards.isUsable("회가 유명해요", SupportedRegion.YEOSU)).isFalse();
	}

	@Test
	@DisplayName("금지어가 우리 문장을 잡지 않는다")
	void bannedWordsDoNotCatchOurOwnCopy() {
		assertThat(RegionCards.isUsable("문화 명소 비중이 높은 편이에요", SupportedRegion.TONGYEONG)).isTrue();
		assertThat(RegionCards.isUsable("바닷가·물가 명소가 많아요", SupportedRegion.TAEAN)).isTrue();
	}

	@Test
	@DisplayName("너무 길거나 빈 문장은 버린다")
	void rejectsBadLengths() {
		assertThat(RegionCards.isUsable("   ", SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable(null, SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable("가".repeat(41), SupportedRegion.TONGYEONG)).isFalse();
		assertThat(RegionCards.isUsable("가".repeat(40), SupportedRegion.TONGYEONG)).isTrue();
	}

	@Test
	@DisplayName("버려진 문장 자리에는 템플릿이 선다 — 한 줄 때문에 나머지를 버리지 않는다")
	void rejectedLinesFallBackPerCard() {
		Map<SupportedRegion, String> written = Map.of(
				SupportedRegion.TONGYEONG, "제주시처럼 한산해요",
				SupportedRegion.YEOSU, "맛집이 몰려 있어요");

		List<RegionCard> cards = RegionCards.of(Interest.FOOD, picked(), written);

		assertThat(sourceOf(cards, SupportedRegion.TONGYEONG)).isEqualTo(CardLineSource.TEMPLATE);
		assertThat(sourceOf(cards, SupportedRegion.YEOSU)).isEqualTo(CardLineSource.LLM);
	}

	@Test
	@DisplayName("카드 순서는 뽑힌 순서 그대로다")
	void keepsIncomingOrder() {
		List<RegionCard> cards = RegionCards.of(Interest.FOOD, picked(), Map.of());

		assertThat(cards).extracting(card -> card.region().shortName()).containsExactly("통영", "여수", "제주시");
	}

	private static String lineOf(List<RegionCard> cards, SupportedRegion region) {
		return cards.stream().filter(card -> card.region() == region).findFirst().orElseThrow().line();
	}


	private static CardLineSource sourceOf(List<RegionCard> cards, SupportedRegion region) {
		return cards.stream().filter(card -> card.region() == region).findFirst().orElseThrow().lineSource();
	}
}
