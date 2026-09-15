package com.peakoff.recommendation.domain;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.List;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import com.peakoff.place.domain.Place;
import com.peakoff.place.domain.PlaceCategory;

/**
 * 발견 슬롯(2+1)의 불변식. 점수 없는 카드가 점수 있는 목록에 섞이거나,
 * 추천이 없는 자리에 홀로 서거나, 같은 장소가 두 자리를 차지하는 일을 생성자가 막는다.
 */
class AlternativesTest {

	private static Place place(String id) {
		return new Place(id, "장소 " + id, 35.8, 129.2, new PlaceCategory("NA", "자연"), null);
	}

	private static Alternative alternative(String id) {
		return new Alternative(place(id), 70, 65,
				List.of(new ScoreFactor("한적도", 70, 70, null), new ScoreFactor("동선 근접도", 55, 30, null)),
				"근거", CandidateSource.REGIONAL_FALLBACK);
	}

	private static Discovery discovery(String id) {
		return new Discovery(place(id), 2.5, "근처에서 아직 잘 알려지지 않은 곳이에요.");
	}

	@Test
	@DisplayName("추천이 있을 때만 발견 장소를 붙일 수 있다")
	void discoveryNeedsRecommendation() {
		Alternatives recommended = Alternatives.of(30, 5, 0, List.of(alternative("a"), alternative("b")));

		Alternatives with = recommended.withDiscovery(discovery("d"));

		assertThat(with.status()).isEqualTo(PlaceOffStatus.RECOMMENDED);
		assertThat(with.picked()).hasSize(2);
		assertThat(with.discovery().place().id()).isEqualTo("d");
		assertThat(recommended.discovery()).isNull();
	}

	@Test
	@DisplayName("대안이 하나도 없는 자리에는 발견만 세우지 않는다")
	void noDiscoveryWithoutRecommendation() {
		Alternatives empty = Alternatives.of(30, 5, 0, List.of());

		assertThat(empty.status()).isNotEqualTo(PlaceOffStatus.RECOMMENDED);
		assertThatThrownBy(() -> empty.withDiscovery(discovery("d")))
				.isInstanceOf(IllegalArgumentException.class);
	}

	@Test
	@DisplayName("발견 장소가 대안 목록에도 있으면 만들 수 없다")
	void discoveryMustNotDuplicateAlternative() {
		Alternatives recommended = Alternatives.of(30, 5, 0, List.of(alternative("a")));

		assertThatThrownBy(() -> recommended.withDiscovery(discovery("a")))
				.isInstanceOf(IllegalArgumentException.class);
	}

	@Test
	@DisplayName("발견 카드는 근거 문구와 0 이상의 거리가 필수다")
	void discoveryValidation() {
		assertThatThrownBy(() -> new Discovery(place("d"), -1, "근거")).isInstanceOf(IllegalArgumentException.class);
		assertThatThrownBy(() -> new Discovery(place("d"), 1, " ")).isInstanceOf(IllegalArgumentException.class);
	}
}
