package com.peakoff.chat.domain;

import java.time.YearMonth;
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

	private List<RegionProfile> picked() {
		return List.of(
				profile(SupportedRegion.TONGYEONG, 75, 0.349),
				profile(SupportedRegion.YEOSU, 71, 0.449),
				profile(SupportedRegion.JEJU, 63, 0.345));
	}

	@Test
	@DisplayName("관심사가 있으면 LLM이 없어도 관심사 줄이 선다")
	void templateInterestLineWithoutLlm() {
		List<RegionCard> cards = RegionCards.of(Interest.FOOD, picked(), Map.of(), Set.of(), null);

		assertThat(cards).hasSize(3);
		assertThat(cards).allSatisfy(card -> {
			assertThat(card.line()).isEqualTo("음식점이 많아요");
			assertThat(card.lineSource()).isEqualTo(CardLineSource.TEMPLATE);
		});
		assertThat(RegionCards.of(Interest.WATER, picked(), Map.of(), Set.of(), null))
				.extracting(RegionCard::line).containsOnly("바닷가·물가 명소가 많아요");
	}

	@Test
	@DisplayName("관심사가 없으면 관심사 줄을 지어 채우지 않는다")
	void noInterestNoLine() {
		List<RegionCard> cards = RegionCards.of(Interest.NONE, picked(), Map.of(), Set.of(), null);

		assertThat(cards).allSatisfy(card -> {
			assertThat(card.line()).isNull();
			assertThat(card.lineSource()).isNull();
		});
	}

	/** "적은 편"은 공사 방문자 수가 중앙값 아래라는 뜻이다. 그 지역에만 붙는다. */
	@Test
	@DisplayName("방문 규모 줄은 방문 규모가 중앙값 아래인 지역에만 붙는다")
	void scaleLineOnlyForSmallerHalf() {
		List<RegionCard> cards = RegionCards.of(Interest.NONE, picked(), Map.of(), Set.of(SupportedRegion.TONGYEONG),
				YearMonth.of(2026, 8));

		assertThat(scaleOf(cards, SupportedRegion.TONGYEONG)).isEqualTo("8월 방문 규모가 작은 편인 지역이에요");
		assertThat(scaleOf(cards, SupportedRegion.JEJU)).isNull();
	}

	/** 관심사가 있으면 두 사실을 한 문장으로 잇고, 그 자리에서는 모델 문장을 쓰지 않는다(2026-09-16). */
	@Test
	@DisplayName("관심사와 방문 규모가 함께 있으면 한 문장으로 합치고 규모 줄은 비운다")
	void mergesInterestAndScaleIntoOneLine() {
		Map<SupportedRegion, String> written = Map.of(SupportedRegion.TONGYEONG, "통영은 바닷가 명소가 많은 편이에요");
		List<RegionCard> cards = RegionCards.of(Interest.WATER, picked(), written,
				Set.of(SupportedRegion.TONGYEONG), YearMonth.of(2026, 7));

		RegionCard tongyeong = cards.stream().filter(card -> card.region() == SupportedRegion.TONGYEONG).findFirst().orElseThrow();
		assertThat(tongyeong.line()).isEqualTo("바닷가·물가 명소가 많고, 7월 방문 규모도 작은 편이에요");
		assertThat(tongyeong.lineSource()).isEqualTo(CardLineSource.TEMPLATE);
		assertThat(tongyeong.scaleLine()).isNull();

		RegionCard jeju = cards.stream().filter(card -> card.region() == SupportedRegion.JEJU).findFirst().orElseThrow();
		assertThat(jeju.line()).isEqualTo("바닷가·물가 명소가 많아요");
		assertThat(jeju.scaleLine()).isNull();

		assertThat(CardLineTemplate.combinedLine(Interest.FOOD, null)).isEqualTo("음식점이 많고, 방문 규모도 작은 편이에요");
	}

	/** 방문자 수는 한 달쯤 늦은 실적이라 "최근"이라 부르지 않는다. 달을 모르면 달을 뺀다(2026-09-16). */
	@Test
	@DisplayName("방문 규모 줄은 기준월을 적고, 모르면 달 없이 말한다 — '최근'은 쓰지 않는다")
	void scaleLineNamesTheMonth() {
		assertThat(CardLineTemplate.fewVisitorsLine(YearMonth.of(2026, 8))).isEqualTo("8월 방문 규모가 작은 편인 지역이에요");
		assertThat(CardLineTemplate.fewVisitorsLine(null)).isEqualTo("방문 규모가 작은 편인 지역이에요");
		assertThat(CardLineTemplate.fewVisitorsLine(null)).doesNotContain("최근");
	}

	@Test
	@DisplayName("쓸 만한 LLM 문장은 템플릿을 덮는다")
	void usableLlmLinesWin() {
		Map<SupportedRegion, String> written = Map.of(SupportedRegion.TONGYEONG, "맛집이 몰려 있는 편이에요");

		List<RegionCard> cards = RegionCards.of(Interest.FOOD, picked(), written, Set.of(), null);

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

		List<RegionCard> cards = RegionCards.of(Interest.FOOD, picked(), written, Set.of(), null);

		assertThat(sourceOf(cards, SupportedRegion.TONGYEONG)).isEqualTo(CardLineSource.TEMPLATE);
		assertThat(sourceOf(cards, SupportedRegion.YEOSU)).isEqualTo(CardLineSource.LLM);
	}

	@Test
	@DisplayName("카드 순서는 뽑힌 순서 그대로다")
	void keepsIncomingOrder() {
		List<RegionCard> cards = RegionCards.of(Interest.FOOD, picked(), Map.of(), Set.of(), null);

		assertThat(cards).extracting(card -> card.region().shortName()).containsExactly("통영", "여수", "제주시");
	}

	private static String lineOf(List<RegionCard> cards, SupportedRegion region) {
		return cards.stream().filter(card -> card.region() == region).findFirst().orElseThrow().line();
	}

	private static String scaleOf(List<RegionCard> cards, SupportedRegion region) {
		return cards.stream().filter(card -> card.region() == region).findFirst().orElseThrow().scaleLine();
	}

	private static CardLineSource sourceOf(List<RegionCard> cards, SupportedRegion region) {
		return cards.stream().filter(card -> card.region() == region).findFirst().orElseThrow().lineSource();
	}
}
