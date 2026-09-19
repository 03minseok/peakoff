package com.peakoff.chat.dto;

import java.util.List;

import com.peakoff.chat.domain.Interest;
import com.peakoff.chat.domain.RegionCard;

/**
 * 챗봇의 답.
 *
 * @param status     어떻게 답했는지. 화면은 이 값으로 갈라 그린다
 * @param basis      어느 기간을 본 값인지. <b>"지금"이 아니다</b> — 공사 자료는 예측이고,
 *                   이 화면은 <b>예측이 닿는 기간 전체</b>를 본다({@code ForecastWindow})
 * @param interest   읽어낸 관심사 이름. 화면이 "식도락" 같은 말을 되비추는 데 쓴다
 * @param crowdedPeriod 그 기간이 <b>열한 곳 어디나 붐비는가</b>. 화면이 한 줄로 알린다
 * @param excludedRegions 방문 규모 때문에 <b>이번 답에서 실제로 비운</b> 지역 이름, 큰 순서. 화면이
 *                   "방문 규모가 큰 A·B·C는 이번엔 뺐어요"라고 잇는다. 빼지 않았으면 빈 목록이고 문장도 없다
 * @param visitorBasis 방문 규모가 어느 달의 실적인지("2026-08"). 카드 아래 출처 줄이 예측 기간과 나란히 적는다.
 *                   방문자 수 자료가 없으면 {@code null}
 * @param notice     가릴 수 없는 조건에 대해 서버가 쓴 말(2026-09-20). {@code UNSUPPORTED}면 답 전체이고,
 *                   {@code OK}면 카드 앞에 서는 한 줄이다. 없으면 {@code null}. 문장은 {@code AskedCondition}이 쓴다
 * @param cards      지역 카드. {@code OK}가 아니면 빈 목록이다
 */
public record ChatResponse(
		ChatStatus status,
		String basis,
		String interest,
		/**
		 * 관심사의 <b>코드</b>. 화면이 문장을 받으러 올 때 그대로 돌려보낸다.
		 *
		 * <p>{@code interest}는 사람에게 보이는 이름("바다")이라 되돌려 받아 해석하면
		 * 표기를 바꾸는 순간 조용히 깨진다. 코드는 화면이 읽지 않는 값이다.
		 */
		String interestCode,
		boolean crowdedPeriod,
		List<String> excludedRegions,
		String visitorBasis,
		String notice,
		List<RegionCardResponse> cards) {

	/** 창을 못 읽었을 때 쓸 말. 며칠인지 모를 뿐 <b>예측을 본다는 사실</b>은 그대로다. */
	private static final String UNKNOWN_BASIS = "예측이 나온 기간";

	/**
	 * @param crowdedPeriod ⚠️ <b>카드 둘이 아니라 그 기간의 열한 곳 전부</b>를 보고 정한 값이다.
	 *                      뽑힌 둘만 보면 거짓이 될 수 있다 — "바다"를 물었을 때 뽑힌 둘이
	 *                      낮은 것은 <b>기간이 붐벼서가 아니라 바닷가 지역이 붐벼서</b>이고,
	 *                      그때 통영은 55%다. 그 상태로 "어디나 붐빈다"고 하면 거짓말이 된다
	 */
	public static ChatResponse ok(String basis, Interest interest, boolean crowdedPeriod,
			List<String> excludedRegions, String visitorBasis, String notice, List<RegionCard> cards) {
		return new ChatResponse(ChatStatus.OK, basis(basis), interest.label(), interest.name(),
				crowdedPeriod, List.copyOf(excludedRegions), visitorBasis, notice,
				cards.stream().map(RegionCardResponse::from).toList());
	}

	public static ChatResponse offTopic(String basis) {
		return new ChatResponse(ChatStatus.OFF_TOPIC, basis(basis), null, null, false, List.of(), null, null, List.of());
	}

	/**
	 * 예측이 닿지 않는 먼 훗날을 물었다.
	 *
	 * <p>⚠️ <b>카드를 함께 주지 않는다.</b> 지금 창의 지역을 붙이면 사용자가 그것을
	 * <b>물어본 시점의 답</b>으로 읽는다 — "내년 여름"을 물었는데 다음 달 자료가 오는 셈이다.
	 * 대신 {@code basis}가 어디까지 볼 수 있는지 말하므로, 화면은 그 기간을 알려 줄 수 있다.
	 */
	/**
	 * 가릴 수 없는 조건만 실린 질문(2026-09-20). 카드 없이 {@code notice}만 나간다 —
	 * 못 하는 것과 물을 방법. 문장은 서버({@code AskedCondition})가 쓰고 화면은 그대로 띄운다.
	 */
	public static ChatResponse unsupported(String basis, String notice) {
		return new ChatResponse(ChatStatus.UNSUPPORTED, basis(basis), null, null, false, List.of(), null, notice,
				List.of());
	}

	public static ChatResponse tooFar(String basis) {
		return new ChatResponse(ChatStatus.TOO_FAR, basis(basis), null, null, false, List.of(), null, null, List.of());
	}

	public static ChatResponse unavailable(String basis) {
		return new ChatResponse(ChatStatus.UNAVAILABLE, basis(basis), null, null, false, List.of(), null, null, List.of());
	}

	/**
	 * 창을 못 읽었을 때도 <b>기간을 말하는 자리는 비우지 않는다.</b>
	 *
	 * <p>화면은 이 값을 문장에 끼워 넣는다("… 예측을 기준으로 찾아드려요").
	 * null이 가면 그 문장이 통째로 무너지거나 "null 예측"이 뜬다.
	 */
	private static String basis(String basis) {
		return basis == null || basis.isBlank() ? UNKNOWN_BASIS : basis;
	}
}
