package com.peakoff.chat.domain;

import java.util.ArrayList;
import java.time.YearMonth;
import java.util.HashSet;
import java.util.List;
import java.util.Optional;
import java.util.Map;
import java.util.Set;
import java.util.random.RandomGenerator;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import com.peakoff.place.domain.SupportedRegion;
import com.peakoff.recommendation.domain.WeightedPicker;

import static org.assertj.core.api.Assertions.assertThat;

class RegionChatPickerTest {

	private final RegionChatPicker picker = new RegionChatPicker(
			new WeightedPicker(RandomGenerator.getDefault()), RegionScaleProvider.NONE);

	private static RegionProfile profile(SupportedRegion region, int calmShare, double foodShare) {
		return new RegionProfile(region, Map.of(Interest.FOOD, foodShare), calmShare, 100);
	}

	/** 방문 규모가 큰 순서. {@code largest(n)}은 앞에서 n곳이다. */
	private static RegionScaleProvider largestFirst(SupportedRegion... order) {
		return new RegionScaleProvider() {
			@Override
			public Set<SupportedRegion> largest(int count) {
				return Set.copyOf(List.of(order).subList(0, Math.min(count, order.length)));
			}

			@Override
			public Set<SupportedRegion> smallerHalf() {
				return Set.of();
			}

			@Override
			public Optional<YearMonth> basisMonth() {
				return Optional.of(YearMonth.of(2026, 8));
			}
		};
	}

	private List<RegionProfile> eleven() {
		return List.of(
				profile(SupportedRegion.TONGYEONG, 65, 0.349),
				profile(SupportedRegion.NAMWON, 62, 0.250),
				profile(SupportedRegion.GAPYEONG, 59, 0.285),
				profile(SupportedRegion.CHUNGJU, 56, 0.224),
				profile(SupportedRegion.TAEAN, 56, 0.170),
				profile(SupportedRegion.YEOSU, 55, 0.449),
				profile(SupportedRegion.CHUNCHEON, 52, 0.288),
				profile(SupportedRegion.GYEONGJU, 48, 0.339),
				profile(SupportedRegion.SOKCHO, 45, 0.401),
				profile(SupportedRegion.SEOGWIPO, 24, 0.319),
				profile(SupportedRegion.JEJU, 22, 0.345));
	}

	@Test
	@DisplayName("관심사는 후보를 거른다 — 몫이 중앙값 이상인 지역만 남는다")
	void interestFiltersByMedianShare() {
		List<RegionProfile> kept = picker.filter(eleven(), Interest.FOOD);

		assertThat(kept).extracting(profile -> profile.region().shortName())
				.containsExactlyInAnyOrder("여수", "속초", "제주시", "통영", "경주", "서귀포시");
	}

	@Test
	@DisplayName("관심사가 없으면 거르지 않는다")
	void noneKeepsEveryone() {
		assertThat(picker.filter(eleven(), Interest.NONE)).hasSize(11);
	}

	@Test
	@DisplayName("예측 자료가 없는 지역은 관심사와 무관하게 빠진다")
	void dropsRegionsWithoutForecast() {
		List<RegionProfile> profiles = new ArrayList<>(eleven());
		profiles.add(new RegionProfile(SupportedRegion.SOKCHO, Map.of(Interest.FOOD, 0.9), null, 0));

		assertThat(picker.filter(profiles, Interest.NONE)).allMatch(RegionProfile::isRankable);
	}

	@Test
	@DisplayName("두 장 다 붐비지 않는 쪽 절반에서 나온다")
	void bothComeFromTheCalmerHalf() {
		int median = 55;
		for (int trial = 0; trial < 200; trial++) {
			List<RegionProfile> picked = picker.pick(eleven(), Interest.NONE);

			assertThat(picked).hasSize(RegionChatPicker.CARD_COUNT);
			assertThat(picked).allMatch(profile -> profile.calmShare() >= median);
		}
	}

	@Test
	@DisplayName("같은 지역이 카드 두 장으로 서지 않는다")
	void neverRepeatsARegion() {
		for (int trial = 0; trial < 200; trial++) {
			List<RegionProfile> picked = picker.pick(eleven(), Interest.FOOD);

			Set<SupportedRegion> regions = new HashSet<>();
			picked.forEach(profile -> regions.add(profile.region()));
			assertThat(regions).hasSize(picked.size());
		}
	}

	@Test
	@DisplayName("매번 같은 조합이 나오지 않는다 — 통 안에서 골고루 뜬다")
	void spreadsAcrossCandidates() {
		Set<SupportedRegion> seen = new HashSet<>();
		Set<String> combinations = new HashSet<>();
		for (int trial = 0; trial < 200; trial++) {
			List<RegionProfile> picked = picker.pick(eleven(), Interest.NONE);
			picked.forEach(profile -> seen.add(profile.region()));
			combinations.add(picked.stream().map(profile -> profile.region().slug()).sorted().toList().toString());
		}

		assertThat(seen).hasSize(6);
		assertThat(combinations).hasSizeGreaterThan(10);
	}

	/** 사람이 몰리는 지역으로 보내지 않는다 — 두 카드 모두에서 방문 규모 상위를 비운다(2026-09-15). */
	@Test
	@DisplayName("두 카드 모두 방문 규모 상위 지역을 비운다")
	void bothCardsSkipLargestRegions() {
		Set<SupportedRegion> large = Set.of(SupportedRegion.JEJU, SupportedRegion.SEOGWIPO, SupportedRegion.GYEONGJU);
		RegionChatPicker scaled = new RegionChatPicker(new WeightedPicker(RandomGenerator.getDefault()),
				largestFirst(SupportedRegion.JEJU, SupportedRegion.SEOGWIPO, SupportedRegion.GYEONGJU));
		// 열한 곳의 위쪽 절반 = 여섯 곳(경주·제주시·서귀포시·통영·남원·가평) → 상위 3곳을 빼도 셋이 남아 줄이지 않는다
		List<RegionProfile> profiles = List.of(
				profile(SupportedRegion.GYEONGJU, 80, 0.3), profile(SupportedRegion.JEJU, 78, 0.3),
				profile(SupportedRegion.SEOGWIPO, 77, 0.3), profile(SupportedRegion.TONGYEONG, 75, 0.3),
				profile(SupportedRegion.NAMWON, 72, 0.3), profile(SupportedRegion.GAPYEONG, 70, 0.3),
				profile(SupportedRegion.CHUNGJU, 40, 0.3), profile(SupportedRegion.SOKCHO, 38, 0.3),
				profile(SupportedRegion.TAEAN, 36, 0.3), profile(SupportedRegion.CHUNCHEON, 30, 0.3),
				profile(SupportedRegion.YEOSU, 28, 0.3));

		for (int i = 0; i < 500; i++) {
			List<RegionProfile> cards = scaled.pick(profiles, Interest.NONE);
			assertThat(cards).hasSize(2);
			assertThat(cards).noneMatch(card -> large.contains(card.region()));
		}
	}

	/** 화면이 "방문 규모가 큰 A·B·C는 이번엔 뺐어요"라고 말할 수 있도록, 실제로 비운 지역을 큰 순서로 함께 돌려준다(2026-09-16). */
	@Test
	@DisplayName("뺀 지역을 큰 순서로 함께 돌려주고, 통에 없던 큰 지역은 뺐다고 하지 않는다")
	void reportsExcludedLargeRegionsInOrder() {
		RegionChatPicker scaled = new RegionChatPicker(new WeightedPicker(RandomGenerator.getDefault()),
				largestFirst(SupportedRegion.JEJU, SupportedRegion.SEOGWIPO, SupportedRegion.GYEONGJU));
		List<RegionProfile> profiles = List.of(
				profile(SupportedRegion.GYEONGJU, 80, 0.3), profile(SupportedRegion.JEJU, 78, 0.3),
				profile(SupportedRegion.SEOGWIPO, 77, 0.3), profile(SupportedRegion.TONGYEONG, 75, 0.3),
				profile(SupportedRegion.NAMWON, 72, 0.3), profile(SupportedRegion.GAPYEONG, 70, 0.3),
				profile(SupportedRegion.CHUNGJU, 40, 0.3), profile(SupportedRegion.SOKCHO, 38, 0.3),
				profile(SupportedRegion.TAEAN, 36, 0.3), profile(SupportedRegion.CHUNCHEON, 30, 0.3),
				profile(SupportedRegion.YEOSU, 28, 0.3));

		RegionChatPicker.Selection selection = scaled.select(profiles, Interest.NONE);
		assertThat(selection.regions()).hasSize(2);
		assertThat(selection.excludedLarge())
				.containsExactly(SupportedRegion.JEJU, SupportedRegion.SEOGWIPO, SupportedRegion.GYEONGJU);

		// 큰 지역이 통(위쪽 절반)에 없으면 뺀 것이 아니다 — 빈 목록이어야 화면이 거짓말을 안 한다
		List<RegionProfile> smallOnly = List.of(
				profile(SupportedRegion.TONGYEONG, 75, 0.3), profile(SupportedRegion.NAMWON, 72, 0.3),
				profile(SupportedRegion.GAPYEONG, 70, 0.3), profile(SupportedRegion.CHUNGJU, 68, 0.3));
		assertThat(scaled.select(smallOnly, Interest.NONE).excludedLarge()).isEmpty();
		assertThat(picker.select(profiles, Interest.NONE).excludedLarge()).isEmpty();
	}

	/**
	 * 8081 실검증(2026-09-15)의 음식 질문 그대로 — 상위 3곳을 빼면 속초·통영만 남아 20번 모두 같은 답이었다.
	 * 둘이면 조합이 하나뿐이므로 3위(경주)만 풀어 셋에서 뽑는다. 1·2위는 여전히 빠진다.
	 */
	@Test
	@DisplayName("상위를 빼고 셋이 안 남으면 빼는 수를 줄인다 — 가장 큰 곳은 끝까지 빠진다")
	void relaxesExclusionWhenFewerThanThreeRemain() {
		RegionChatPicker scaled = new RegionChatPicker(new WeightedPicker(RandomGenerator.getDefault()),
				largestFirst(SupportedRegion.JEJU, SupportedRegion.SEOGWIPO, SupportedRegion.GYEONGJU));
		List<RegionProfile> food = List.of(
				profile(SupportedRegion.TONGYEONG, 75, 0.35), profile(SupportedRegion.GYEONGJU, 65, 0.34),
				profile(SupportedRegion.SOKCHO, 65, 0.40), profile(SupportedRegion.SEOGWIPO, 64, 0.32),
				profile(SupportedRegion.JEJU, 62, 0.35));

		Set<String> combinations = new HashSet<>();
		for (int i = 0; i < 300; i++) {
			List<RegionProfile> cards = scaled.pick(food, Interest.NONE);
			assertThat(cards).hasSize(2);
			assertThat(cards).noneMatch(card -> card.region() == SupportedRegion.JEJU || card.region() == SupportedRegion.SEOGWIPO);
			combinations.add(cards.stream().map(card -> card.region().slug()).sorted().toList().toString());
		}
		assertThat(combinations).hasSize(3);
	}

	@Test
	@DisplayName("하나만 빼도 셋이 안 되면 통 전체에서 뽑는다 — 빈 카드보다 낫다")
	void usesWholePoolWhenEvenOneExclusionLeavesTooFew() {
		RegionChatPicker scaled = new RegionChatPicker(new WeightedPicker(RandomGenerator.getDefault()),
				largestFirst(SupportedRegion.JEJU, SupportedRegion.SEOGWIPO, SupportedRegion.GYEONGJU));
		List<RegionProfile> profiles = List.of(
				profile(SupportedRegion.JEJU, 70, 0.3), profile(SupportedRegion.SEOGWIPO, 65, 0.3),
				profile(SupportedRegion.TONGYEONG, 60, 0.3));

		Set<SupportedRegion> seen = new HashSet<>();
		for (int i = 0; i < 200; i++) {
			List<RegionProfile> cards = scaled.pick(profiles, Interest.NONE);
			assertThat(cards).hasSize(2);
			cards.forEach(card -> seen.add(card.region()));
		}
		assertThat(seen).containsExactlyInAnyOrder(SupportedRegion.JEJU, SupportedRegion.SEOGWIPO, SupportedRegion.TONGYEONG);
	}

	@Test
	@DisplayName("후보가 둘뿐이면 둘 다 세운다")
	void keepsSmallCandidateSets() {
		List<RegionProfile> two = List.of(profile(SupportedRegion.TONGYEONG, 65, 0.34), profile(SupportedRegion.JEJU, 22, 0.34));

		assertThat(picker.pick(two, Interest.NONE)).hasSize(2);
	}

	@Test
	@DisplayName("후보가 없으면 빈 목록이다 — 채우려고 자격 없는 지역을 넣지 않는다")
	void emptyWhenNothingQualifies() {
		List<RegionProfile> noForecast = List.of(new RegionProfile(SupportedRegion.JEJU, Map.of(), null, 0));

		assertThat(picker.pick(noForecast, Interest.FOOD)).isEmpty();
	}

	@Test
	@DisplayName("붐빔이 과반인지는 붐비지 않음 비율 50 미만으로 가른다 — 과반이라는 뜻 말고 근거를 두지 않는다")
	void mostlyCrowdedMeansMajority() {
		assertThat(profile(SupportedRegion.TONGYEONG, 49, 0.3).isMostlyCrowded()).isTrue();
		assertThat(profile(SupportedRegion.TONGYEONG, 50, 0.3).isMostlyCrowded()).isFalse();
		assertThat(new RegionProfile(SupportedRegion.JEJU, Map.of(), null, 0).isMostlyCrowded()).isFalse();
	}
}
