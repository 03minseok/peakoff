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
 *   <li><b>비우기</b> — 공사 방문자 수로 본 <b>최근 방문 규모 상위 {@value #LARGE_REGION_COUNT}곳을 카드 1에서만</b> 뺀다(2026-09-16).
 *       남은 곳이 {@value #MIN_CHOICES}곳 미만이면 빼는 수를 2곳 → 1곳으로 줄인다</li>
 *   <li><b>뽑기</b> — 카드 1은 비우고 남은 곳에서, <b>카드 2는 통 전체에서</b> 카드 1만 빼고. 둘 다 <b>균등</b> 무작위</li>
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
 * <h2>체급 제외를 카드 1에만 건다 (S1, 2026-09-16)</h2>
 * 두 카드 모두에서 큰 지역을 빼던 때는 <b>뽑을 곳이 3곳으로 굳었다.</b> 관심사 gate가 열 곳을 정확히 다섯으로 자르고
 * (중앙값 = 절반) 그중 한둘이 방문 규모 상위라, 빼고 나면 셋이 남는다. 셋에서 둘을 뽑으니 조합이 셋이고
 * <b>각 지역이 답의 3분의 2에 나온다</b> — 바다를 물으면 통영·속초·태안만 돌아가던 것이 이것이다.
 *
 * <p>그래서 안전장치를 <b>한 장에만</b> 건다. 카드 1은 전과 똑같이 큰 지역을 빼고 뽑고, 카드 2는 같은 통에서
 * <b>체급을 이유로 빼지 않는다.</b> ⚠️ 큰 지역을 일부러 넣는 것이 아니다 — 자격을 돌려줄 뿐이고 뽑기는 균등이다.
 *
 * <p><b>스냅샷 시뮬레이션</b>(analysis/region-scale/chat_card_split_sim.py, 2026-09-14 스냅샷 · 창 29개 × 관심사 9 × 444회 —
 * 서비스를 돌린 것이 아니라 같은 규칙을 재현한 계산):
 * <pre>
 *                     고유 조합  HHI     최대 노출   고유 지역  50 미만  상위3 노출  두 장 다 상위3
 *   전 (두 카드 모두)     156   0.1295  통영 19.5%     9곳     8.0%     13.3%        1.4%
 *   후 (카드 1만)         253   0.1150  통영 17.1%    10곳     7.9%     23.2%        5.3%
 *   참고: 체급 제외 없음   254   0.1121      15.8%    10곳     7.8%     28.2%        7.5%
 * </pre>
 * 바다에서 뽑을 곳이 3 → 4곳, 조합이 3 → 6가지가 되고 통영·태안의 반복 노출이 각각 5%p 넘게 준다.
 * 대가는 상위 3곳 노출 +9.9%p인데, <b>10곳 균등 무작위면 30.0%</b>이므로 23.2%는 여전히 억제 쪽이고,
 * <b>시뮬레이션 응답의 94.7%에서 방문 규모 상위 3개 지역이 아닌 곳이 최소 한 곳 포함</b>된다 — 카드 1이 그것을 구조로 보장한다.
 *
 * <p><b>실데이터 동작 확인</b>은 위와 따로 했다(2026-09-16, 로컬 확인용 서버 · 실키 — 다른 날짜의 자료). 바다 질문 120응답에서
 * 카드 1에서 빠지는 서귀포시가 40응답에 올랐고 첫 자리 20 · 둘째 자리 20, 통 밖 지역·두 장 모두 체급 지역·문장 어긋남은 0이었다.
 *
 * <h2>⚠️ 아래쪽에서 하나를 일부러 끼우지 않는다 (2026-09-08에 되돌렸다)</h2>
 * 두 장을 주면서 한 장은 우리가 알고도 덜 좋은 곳을 넣으면 고를 것이 하나뿐이다.
 * 위의 카드 2도 같다 — <b>큰 지역을 넣는 자리가 아니라 체급을 안 보는 자리</b>다.
 *
 * <h2>⚠️ 자격선 안에서는 가중이 아니라 균등이다</h2>
 * 먼저 잘라 낸 뒤 남은 비율 차는 우열이 아니라 잔차다. 그 잔차로 기울이면 위쪽 한둘만 나와 우리가 미는 지역이
 * 새로운 혼잡지가 된다.
 *
 * <h2>표시 순서를 섞는다 (2026-09-16)</h2>
 * 카드에 숫자를 적지 않으므로 줄 세울 값이 화면에 없다 — 화면에 없는 값으로 줄 세우지 않는다.
 * 다만 뽑힌 순서 그대로 내보내면 <b>카드 1(체급 적용)이 늘 먼저</b> 서서 "둘째 카드가 늘 더 큰 데"가 패턴으로 읽힌다.
 * 그래서 내보내기 직전에 한 번 섞는다. <b>한 답 안에서는 고정</b>이다 — 서버가 섞어 보낸 뒤로는 아무도 다시 섞지 않고,
 * 화면은 받은 순서대로 그려 대화 기록에 그대로 남는다.
 */
@Component
public class RegionChatPicker {

	/** 카드로 세울 지역 수. 고를 것이 적을수록 고르기 쉽다 — 셋에서 둘로 줄였다(2026-09-06). */
	public static final int CARD_COUNT = 2;

	/** 뽑기 통의 최소 크기. 통이 둘~셋이면 늘 같은 조합이 나가 그 지역이 새로운 혼잡지가 된다. */
	private static final int MIN_POOL = 4;

	/** <b>카드 1에서</b> 비우는 방문 규모 상위 지역 수(2026-09-16부터 카드 1만). 실측에서 상위 3곳이 13개월 내내 같았다. */
	static final int LARGE_REGION_COUNT = 3;

	/**
	 * 상위를 뺀 뒤 <b>카드 1이 고를 수 있어야 하는</b> 최소 지역 수.
	 *
	 * <p>카드 2가 통 전체에서 나오게 된 뒤로도 이 값은 그대로다. 카드 1의 선택지가 하나로 줄면
	 * 그 자리가 매번 같은 지역이 되어, 조합이 굳지는 않아도 <b>한 지역이 답의 절반을 차지한다.</b>
	 */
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
	 * @param regions       <b>표시 순서</b>의 지역(2026-09-16부터 뽑힌 순서를 한 번 섞는다). 후보가 모자라면 그만큼만
	 * @param excludedLarge 통에 있었는데 방문 규모 때문에 <b>카드 1에서</b> 비운 지역, <b>큰 순서</b>(2026-09-16).
	 *                      ⚠️ 뜻이 좁아졌다 — 이 지역들도 <b>카드 2에는 오를 수 있다.</b> 빼지 않았으면 빈 목록이고,
	 *                      통에 없던 큰 지역은 넣지 않는다. 뺀 적 없는 것을 뺐다고 말하지 않기 위해서다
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
		List<RegionProfile> drawn = new ArrayList<>();

		// 카드 1 — 방문 규모 상위를 빼고 뽑는다. 이 한 장이 "큰 지역으로 몰아주지 않는다"를 구조로 지킨다.
		picker.pickEvenly(without(pool, scale.largest(excluded))).ifPresent(drawn::add);

		/*
		 * 카드 2 — 같은 통에서 <b>체급을 이유로 빼지 않는다.</b> 카드 1만 제외하고 균등.
		 * 카드 1을 못 뽑았으면(통이 전부 큰 지역인 드문 경우) 여기서 두 장을 채운다.
		 */
		List<RegionProfile> rest = new ArrayList<>(pool);
		rest.removeAll(drawn);
		drawEvenly(rest, drawn, CARD_COUNT - drawn.size());

		return new Selection(shuffled(drawn), excludedInOrder(pool, excluded));
	}

	/**
	 * 뽑을 곳. 방문 규모 상위 {@value #LARGE_REGION_COUNT}곳을 빼 보고, 남은 곳이 {@value #MIN_CHOICES}곳 미만이면
	 * 빼는 수를 하나씩 줄인다(3 → 2 → 1). 하나만 빼도 모자라면 통 전체다.
	 *
	 * <p>⚠️ <b>카드 1의 선택지가 좁으면 그 자리가 매번 같은 지역이 된다</b>(2026-09-15, 8081 실검증). 음식을 물으면 통이
	 * 통영·경주·속초·서귀포인데 상위 3곳을 빼면 속초·통영만 남아 20번 모두 같은 답이 나왔다 —
	 * "같은 곳으로 모두를 보내지 않는다"와 정면으로 어긋난다. 셋이면 카드 1이 셋으로 갈린다.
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

	/**
	 * 표시 순서를 한 번 섞는다.
	 *
	 * <p>카드 1은 체급 제외를 지나고 카드 2는 안 지나므로, 뽑힌 순서 그대로 내보내면 <b>큰 지역이 늘 둘째 자리</b>에 선다.
	 * 사용자는 그 규칙성을 알아채고 "둘째는 늘 더 큰 데"로 읽는다. 뽑기가 정한 것은 <b>어느 둘인가</b>이지
	 * <b>누가 먼저인가</b>가 아니므로, 내보내기 직전에 섞어 그 정보를 지운다.
	 *
	 * <p>같은 {@code pickEvenly}를 쓰므로 시험에서 난수를 고정하면 순서도 결정된다.
	 */
	private List<RegionProfile> shuffled(List<RegionProfile> drawn) {
		List<RegionProfile> ordered = new ArrayList<>();
		drawEvenly(new ArrayList<>(drawn), ordered, drawn.size());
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
