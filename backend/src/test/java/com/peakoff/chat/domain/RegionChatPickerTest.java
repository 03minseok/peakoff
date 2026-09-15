package com.peakoff.chat.domain;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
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

	private static RegionScaleProvider largest(Set<SupportedRegion> large) {
		return new RegionScaleProvider() {
			@Override
			public Set<SupportedRegion> largest(int count) {
				return large;
			}

			@Override
			public Set<SupportedRegion> smallerHalf() {
				return Set.of();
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
		Set<SupportedRegion> large = Set.of(SupportedRegion.GYEONGJU, SupportedRegion.JEJU);
		RegionChatPicker scaled = new RegionChatPicker(new WeightedPicker(RandomGenerator.getDefault()), largest(large));
		List<RegionProfile> profiles = List.of(
				profile(SupportedRegion.GYEONGJU, 80, 0.3), profile(SupportedRegion.JEJU, 78, 0.3),
				profile(SupportedRegion.TONGYEONG, 75, 0.3), profile(SupportedRegion.NAMWON, 72, 0.3),
				profile(SupportedRegion.GAPYEONG, 70, 0.3), profile(SupportedRegion.CHUNGJU, 68, 0.3));

		for (int i = 0; i < 500; i++) {
			List<RegionProfile> cards = scaled.pick(profiles, Interest.NONE);
			assertThat(cards).hasSize(2);
			assertThat(cards).noneMatch(card -> large.contains(card.region()));
		}
	}

	@Test
	@DisplayName("상위를 빼면 둘이 안 될 때는 뺐던 곳으로 채운다 — 빈 카드보다 낫다")
	void fillsFromLargestWhenTooFewRemain() {
		RegionChatPicker scaled = new RegionChatPicker(new WeightedPicker(RandomGenerator.getDefault()),
				largest(Set.of(SupportedRegion.JEJU, SupportedRegion.SEOGWIPO)));
		List<RegionProfile> profiles = List.of(
				profile(SupportedRegion.JEJU, 70, 0.3), profile(SupportedRegion.SEOGWIPO, 65, 0.3),
				profile(SupportedRegion.TONGYEONG, 60, 0.3));

		for (int i = 0; i < 100; i++) {
			List<RegionProfile> cards = scaled.pick(profiles, Interest.NONE);
			assertThat(cards).hasSize(2);
			assertThat(cards).anyMatch(card -> card.region() == SupportedRegion.TONGYEONG);
		}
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
