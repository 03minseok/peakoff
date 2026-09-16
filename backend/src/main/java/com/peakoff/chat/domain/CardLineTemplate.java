package com.peakoff.chat.domain;


/**
 * 카드 문장의 서버 템플릿. LLM이 없거나 그 문장이 검증에 걸리면 이것이 자리를 지킨다.
 *
 * <h2>자료는 뒤에서 돌고, 카드는 결론만 말한다 (2026-09-16, 사용자 결정)</h2>
 * 방문 규모·기준월·비율 같은 자료 사정은 지역을 고르는 데만 쓰고 카드에 적지 않는다. 카드는 한 문장이다 —
 * "바닷가·물가 명소가 많고, 한적한 편이에요". 두 절이 각각 <b>확인한 사실</b>에서 온다.
 * <ol>
 *   <li>관심사 절 — 그 분류의 몫이 중앙값 이상이라 통과한 지역이다</li>
 *   <li>한적 절 — 물어본 기간의 예측 관측 중 붐비지 않는 것이 <b>과반</b>인 지역이다({@code RegionProfile#CALM_MAJORITY}).
 *       과반이 아니면 이 절이 빠지고, 챗봇의 앞말이 "붐비는 날이 많을 것 같아요"라고 말한다</li>
 * </ol>
 * 예전의 "한적 N%"·"평소보다 한적한 곳이 많은(많지는 않은) 편"과 40% 경계, "N월 방문 규모가 작은 편"은 걷어냈다.
 */
public final class CardLineTemplate {

	/** 한적 절만 있을 때(관심사 없음). */
	static final String CALM_ONLY = "한적한 편이에요";

	private CardLineTemplate() {
	}

	/**
	 * 카드 한 문장. 관심사와 한적 여부에서 나온다.
	 *
	 * @param interest 질문의 관심사. 지역을 가르지 않는 관심사면 관심사 절이 없다
	 * @param calm     그 기간 붐비지 않는 관측이 과반인가
	 * @return 문장. 둘 다 없으면 {@code null} — 말할 사실이 없는 줄을 지어 채우지 않는다
	 */
	public static String line(Interest interest, boolean calm) {
		String interestClause = interestClause(interest);
		if (interestClause == null) {
			return calm ? CALM_ONLY : null;
		}
		return calm
				? "%s 많고, %s".formatted(interestClause, CALM_ONLY)
				: "%s 많아요".formatted(interestClause);
	}

	/** "바닷가·물가 명소가" — 주어와 조사까지. 관심사가 없으면 {@code null}. */
	private static String interestClause(Interest interest) {
		if (interest == null || !interest.filtersRegions()) {
			return null;
		}
		String noun = interest.noun();
		return noun + subjectParticle(noun);
	}

	/** 받침이 있으면 "이", 없으면 "가". 한글이 아니면 "가". */
	private static String subjectParticle(String word) {
		char last = word.charAt(word.length() - 1);
		if (last < '가' || last > '힣') {
			return "가";
		}
		return (last - '가') % 28 == 0 ? "가" : "이";
	}
}
