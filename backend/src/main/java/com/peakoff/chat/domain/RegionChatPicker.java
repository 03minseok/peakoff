package com.peakoff.chat.domain;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.stream.Collectors;

import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

import com.peakoff.place.domain.SupportedRegion;
import com.peakoff.recommendation.domain.WeightedPicker;

/**
 * 질문 하나에 지역 둘을 고른다. <b>거르기가 먼저, 뽑기가 마지막.</b>
 *
 * <h2>목표 — 사람이 덜 몰리는 지역으로 보낸다 (2026-09-15)</h2>
 * 카드는 지역끼리 <b>차이를 보이는</b> 자리가 아니라 <b>추천</b>이다. 그래서 층이 넷이다.
 * <ol>
 *   <li><b>거르기</b> — 관심사의 몫이 중앙값 이상인 지역만 남긴다</li>
 *   <li><b>자르기</b> — 그 기간 <b>붐비지 않는(보통+한적) 관측 비율</b> 순으로 위쪽 절반, 최소 {@value #MIN_POOL}곳</li>
 *   <li><b>비우기</b> — 공사 방문자 수로 본 <b>최근 방문 규모 상위 {@value #LARGE_REGION_COUNT}곳을 두 카드 모두에서</b> 뺀다.
 *       남은 곳이 {@value #MIN_CHOICES}곳 미만이면 빼는 수를 2곳 → 1곳으로 줄인다</li>
 *   <li><b>뽑기</b> — 남은 곳에서 둘을 <b>균등</b> 무작위로</li>
 * </ol>
 * 관심사도 체급도 점수로 만들지 않는다. 더하기 시작하면 1등의 이유를 설명할 수 없다.
 *
 * <h2>왜 한적이 아니라 붐비지 않음인가</h2>
 * 과제가 피하려는 것은 붐빔이다. 주말에는 한적 비율이 열 곳 모두 7~18%라 순위가 무작위였고,
 * 붐비지 않음 비율은 36~64%로 갈린다. {@link RegionProfile} 참고.
 *
 * <h2>왜 상위를 빼고 균등인가 — 하위에 가중하지 않는다</h2>
 * 방문 규모가 가장 작은 곳에 가중하면 <b>그 지역이 새로운 쏠림 대상</b>이 된다. 확실한 신호(상위는 13개월
 * 내내 제주시·서귀포·경주로 같다)로 한 번 빼고, 나머지는 우열을 매기지 않는다. PLACE OFF의 WeightedPicker와 같은 논리다.
 * 실측(analysis/region-scale/chat_calm_sim.py, 스냅샷 2026-09-14, 창 29개 × 관심사 9): 줄이지 않고 3곳을 늘 빼면
 * 상위 3곳 카드 2.1%지만 <b>뽑을 곳이 딱 둘이라 조합이 굳는 경우가 31.4%</b>(주말 52.8%)였다. 3 → 2 → 1로 줄이면
 * 굳는 경우 0%, 상위 3곳 카드 13.3%(서귀포 10.2 · 경주 3.1 · 제주시 0), 한 지역 최대 19.5%(통영), 카드 붐빔 비율 33.4%.
 *
 * <h2>⚠️ 아래쪽에서 하나를 일부러 끼우지 않는다 (2026-09-08에 되돌렸다)</h2>
 * 두 장을 주면서 한 장은 우리가 알고도 덜 좋은 곳을 넣으면 고를 것이 하나뿐이다.
 *
 * <h2>⚠️ 자격선 안에서는 가중이 아니라 균등이다</h2>
 * 먼저 잘라 낸 뒤 남은 비율 차는 우열이 아니라 잔차다. 그 잔차로 기울이면 위쪽 한둘만 나와 우리가 미는 지역이
 * 새로운 혼잡지가 된다.
 *
 * <h2>표시 순서는 뽑힌 순서다</h2>
 * 카드에 숫자를 적지 않으므로 줄 세울 값이 화면에 없다 — 화면에 없는 값으로 줄 세우지 않는다.
 */
@Component
public class RegionChatPicker {

	/** 카드로 세울 지역 수. 고를 것이 적을수록 고르기 쉽다 — 셋에서 둘로 줄였다(2026-09-06). */
	public static final int CARD_COUNT = 2;

	/** 뽑기 통의 최소 크기. 통이 둘~셋이면 늘 같은 조합이 나가 그 지역이 새로운 혼잡지가 된다. */
	private static final int MIN_POOL = 4;

	/** 두 카드 모두에서 비우는 방문 규모 상위 지역 수. 실측에서 상위 3곳이 13개월 내내 같았다. */
	static final int LARGE_REGION_COUNT = 3;

	/** 상위를 뺀 뒤 남아야 하는 최소 지역 수. 둘을 뽑으므로 셋은 있어야 조합이 하나로 굳지 않는다. */
	static final int MIN_CHOICES = 3;

	private final WeightedPicker picker;
	private final RegionScaleProvider scale;

	/** 스프링용. 실데이터가 아니면 체급 빈이 없으므로 {@link RegionScaleProvider#NONE}이 자리를 지킨다. */
	@Autowired
	public RegionChatPicker(WeightedPicker picker, ObjectProvider<RegionScaleProvider> scale) {
		this(picker, scale.getIfAvailable(() -> RegionScaleProvider.NONE));
	}

	public RegionChatPicker(WeightedPicker picker, RegionScaleProvider scale) {
		this.picker = picker;
		this.scale = scale;
	}

	/**
	 * @param profiles 지역 프로필 전체. 순서는 상관없다
	 * @param interest 질문에서 읽은 관심사. {@link Interest#NONE}이면 거르지 않는다
	 * @return 뽑힌 순서의 둘. 후보가 모자라면 그만큼만 — <b>채우려고 자격 없는 지역을 넣지 않는다</b>
	 */
	public List<RegionProfile> pick(List<RegionProfile> profiles, Interest interest) {
		return select(profiles, interest).regions();
	}

	/**
	 * 뽑힌 지역과 <b>그 과정에서 실제로 비운 지역</b>.
	 *
	 * <p>제외를 응답에 함께 실어야 화면이 "방문 규모가 큰 A·B·C는 이번엔 뺐어요"라고 말할 수 있다(2026-09-16).
	 * 뺀 곳을 말하지 않으면 사용자는 왜 이 둘인지 알 길이 없고, 큰 지역을 빼는 규칙이 있다는 것도 모른다.
	 *
	 * @param regions       뽑힌 순서의 지역. 후보가 모자라면 그만큼만
	 * @param excludedLarge 통에 있었는데 방문 규모 때문에 비운 지역, <b>큰 순서</b>. 빼지 않았으면 빈 목록 —
	 *                      통에 없던 큰 지역은 여기 넣지 않는다. 뺀 적 없는 것을 뺐다고 말하지 않기 위해서다
	 */
	public record Selection(List<RegionProfile> regions, List<SupportedRegion> excludedLarge) {
		public static final Selection EMPTY = new Selection(List.of(), List.of());
	}

	public Selection select(List<RegionProfile> profiles, Interest interest) {
		List<RegionProfile> candidates = filter(profiles, interest);
		if (candidates.isEmpty()) {
			return Selection.EMPTY;
		}
		return draw(candidates);
	}

	/**
	 * 자격을 갖춘 후보만 남긴다. 예측 자료가 없는 지역은 관심사와 무관하게 먼저 빠진다.
	 * 밖으로도 열어 둔다 — 개발용 확인 경로가 거른 결과와 뽑은 결과를 나란히 보여야 한다.
	 */
	public List<RegionProfile> filter(List<RegionProfile> profiles, Interest interest) {
		List<RegionProfile> rankable = profiles.stream()
				.filter(RegionProfile::isRankable)
				.toList();
		if (interest == null || !interest.filtersRegions() || rankable.isEmpty()) {
			return rankable;
		}

		double cut = medianShare(rankable, interest);
		List<RegionProfile> kept = rankable.stream()
				.filter(profile -> profile.shareOf(interest) >= cut)
				.toList();
		// 절반 넘게 몫이 0이면 중앙값도 0이라 모두 통과한다 — 그 관심사는 애초에 지역을 가르지 못한다.
		return kept.isEmpty() ? rankable : kept;
	}

	private static double medianShare(List<RegionProfile> profiles, Interest interest) {
		double[] shares = profiles.stream()
				.mapToDouble(profile -> profile.shareOf(interest))
				.sorted()
				.toArray();
		int middle = shares.length / 2;
		return shares.length % 2 == 1
				? shares[middle]
				: (shares[middle - 1] + shares[middle]) / 2;
	}

	private Selection draw(List<RegionProfile> candidates) {
		List<RegionProfile> ranked = candidates.stream()
				.sorted(Comparator.comparingInt(RegionProfile::calmShare).reversed())
				.toList();

		// 홀수면 위쪽이 한 자리 더 갖는다.
		int half = (ranked.size() + 1) / 2;
		List<RegionProfile> pool = ranked.subList(0, Math.min(Math.max(half, MIN_POOL), ranked.size()));

		int excluded = exclusionCount(pool);
		List<RegionProfile> choices = without(pool, scale.largest(excluded));
		List<RegionProfile> drawn = new ArrayList<>();
		drawEvenly(new ArrayList<>(choices), drawn, CARD_COUNT);
		return new Selection(List.copyOf(drawn), excludedInOrder(pool, excluded));
	}

	/**
	 * 뽑을 곳. 방문 규모 상위 {@value #LARGE_REGION_COUNT}곳을 빼 보고, 남은 곳이 {@value #MIN_CHOICES}곳 미만이면
	 * 빼는 수를 하나씩 줄인다(3 → 2 → 1). 하나만 빼도 모자라면 통 전체다.
	 *
	 * <p>⚠️ <b>둘을 뽑는데 남은 곳이 둘이면 매번 같은 조합이다</b>(2026-09-15, 8081 실검증). 음식을 물으면 통이
	 * 통영·경주·속초·서귀포인데 상위 3곳을 빼면 속초·통영만 남아 20번 모두 같은 답이 나왔다 —
	 * "같은 곳으로 모두를 보내지 않는다"와 정면으로 어긋난다. 셋이면 조합이 셋이다.
	 * 줄일 때는 <b>가장 큰 곳부터 끝까지 뺀 채로 둔다</b> — 2곳 제외는 3위만 풀어 준다.
	 */
	private int exclusionCount(List<RegionProfile> pool) {
		for (int excluded = LARGE_REGION_COUNT; excluded > 0; excluded--) {
			if (without(pool, scale.largest(excluded)).size() >= MIN_CHOICES) {
				return excluded;
			}
		}
		return 0;
	}

	private static List<RegionProfile> without(List<RegionProfile> pool, Set<SupportedRegion> large) {
		return pool.stream()
				.filter(profile -> !large.contains(profile.region()))
				.toList();
	}

	/**
	 * 실제로 비운 지역을 <b>큰 순서</b>로. {@code largest(n)}은 집합이라 순서가 없으므로
	 * 1위 · 1~2위 · 1~3위를 차례로 물어 새로 드는 곳을 잇는다. 통에 없던 지역은 뺀 것이 아니라 넣지 않는다.
	 */
	private List<SupportedRegion> excludedInOrder(List<RegionProfile> pool, int excluded) {
		Set<SupportedRegion> inPool = pool.stream().map(RegionProfile::region).collect(Collectors.toSet());
		List<SupportedRegion> ordered = new ArrayList<>();
		for (int rank = 1; rank <= excluded; rank++) {
			for (SupportedRegion region : scale.largest(rank)) {
				if (inPool.contains(region) && !ordered.contains(region)) {
					ordered.add(region);
				}
			}
		}
		return List.copyOf(ordered);
	}

	/** 뽑은 것을 통에서 빼 가며 채운다. 빼지 않으면 같은 지역이 카드 두 장으로 선다. */
	private void drawEvenly(List<RegionProfile> pool, List<RegionProfile> into, int count) {
		for (int i = 0; i < count && !pool.isEmpty(); i++) {
			Optional<RegionProfile> drawn = picker.pickEvenly(pool);
			if (drawn.isEmpty()) {
				return;
			}
			pool.remove(drawn.get());
			into.add(drawn.get());
		}
	}
}
