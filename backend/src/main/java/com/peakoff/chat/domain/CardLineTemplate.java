package com.peakoff.chat.domain;

/**
 * 카드 문장의 서버 템플릿. <b>문장은 여기서만 나온다</b>(2026-09-16, LLM ② 제거).
 *
 * <h2>자료는 뒤에서 돌고, 카드는 결론만 말한다 (2026-09-16, 사용자 결정)</h2>
 * 방문 규모·기준월·비율 같은 자료 사정은 지역을 고르는 데만 쓰고 카드에 적지 않는다. 카드는 한 문장이다 —
 * "바닷가·물가 명소가 많고, 한적한 편이에요". 두 절이 각각 <b>확인한 사실</b>에서 온다.
 * <ol>
 *   <li>관심사 절 — 그 분류의 몫이 중앙값 이상이라 통과한 지역이다</li>
 *   <li>한적 절 — 물어본 기간의 예측 관측 중 붐비지 않는 것이 <b>과반</b>인 지역이다({@code RegionProfile#CALM_MAJORITY}).
 *       과반이 아니면 이 절이 빠지고, 챗봇의 앞말이 "붐비는 날이 많을 것 같아요"라고 말한다</li>
 * </ol>
 *
 * <h2>두 카드의 어순을 바꾼다</h2>
 * 한 답의 두 카드가 글자까지 같으면 밋밋하다. 같은 사실을 자리마다 다른 어순으로 적는다 — 새 주장은 없다.
 * "붐비는 날이 적은 편"은 과반 규칙을 그대로 옮긴 말이라 "한적한 편"과 근거가 같다.
 * <pre>
 *                    1번 카드                                  2번 카드
 *   관심사 + 한적    바닷가·물가 명소가 많고, 한적한 편이에요   한적한 편이고, 바닷가·물가 명소도 많아요
 *   관심사만         바닷가·물가 명소가 많아요                  바닷가·물가 명소가 많은 편이에요
 *   한적만           한적한 편이에요                            붐비는 날이 적은 편이에요
 * </pre>
 *
 * <p>예전의 "한적 N%"·"평소보다 한적한 곳이 많은(많지는 않은) 편"과 40% 경계, "N월 방문 규모가 작은 편"은 걷어냈다.
 */
public final class CardLineTemplate {

	private static final String[] CALM_ONLY = {"한적한 편이에요", "붐비는 날이 적은 편이에요"};

	private CardLineTemplate() {
	}

	/**
	 * 카드 한 문장. 관심사와 한적 여부에서 나오고, 자리가 어순을 정한다.
	 *
	 * @param interest 질문의 관심사. 지역을 가르지 않는 관심사면 관심사 절이 없다
	 * @param calm     그 기간 붐비지 않는 관측이 과반인가
	 * @param position 카드 자리(0부터). 홀수 자리는 어순을 바꾼다
	 * @return 문장. 둘 다 없으면 {@code null} — 말할 사실이 없는 줄을 지어 채우지 않는다
	 */
	public static String line(Interest interest, boolean calm, int position) {
		boolean alternate = position % 2 == 1;
		if (interest == null || !interest.filtersRegions()) {
			return calm ? CALM_ONLY[alternate ? 1 : 0] : null;
		}
		String noun = interest.noun();
		String subject = noun + subjectParticle(noun);
		if (calm) {
			return alternate
					? "%s, %s도 많아요".formatted(CALM_ONLY[0].replace("이에요", "이고"), noun)
					: "%s 많고, %s".formatted(subject, CALM_ONLY[0]);
		}
		return alternate
				? "%s 많은 편이에요".formatted(subject)
				: "%s 많아요".formatted(subject);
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
