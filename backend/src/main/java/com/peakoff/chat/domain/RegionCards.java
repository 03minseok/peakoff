package com.peakoff.chat.domain;

import java.util.ArrayList;
import java.util.List;

/**
 * 뽑힌 지역을 카드로 만든다. 문장은 <b>서버 템플릿이 전담</b>한다({@link CardLineTemplate}).
 *
 * <p>2026-09-16까지는 모델이 쓴 문장을 검증(40자·숫자·금칙어·타지역명)해 템플릿 위에 덮었다.
 * 실측에서 통과한 문장이 템플릿과 대동소이해 그 경로를 통째로 뺐다 — 검증 코드도 함께 사라졌다.
 * "계산하지 않은 것을 근거로 말하지 않는다"는 이제 템플릿이 사실 두 가지에서만 문장을 만드는 것으로 지킨다.
 *
 * <p>한 답의 두 카드가 같은 문장이면 밋밋하다. 사실은 같되 <b>카드 순서로 어순을 바꾼다</b> —
 * 무작위가 아니라 자리로 정하므로 같은 뽑기에 같은 문장이 나온다.
 */
public final class RegionCards {

	private RegionCards() {
	}

	/**
	 * @param interest 질문의 관심사. 없으면 관심사 절이 없다
	 * @param picked   뽑힌 순서의 지역. {@code calmShare}가 한적 절을 정하고, 순서가 어순을 정한다
	 */
	public static List<RegionCard> of(Interest interest, List<RegionProfile> picked) {
		List<RegionCard> cards = new ArrayList<>();
		for (int i = 0; i < picked.size(); i++) {
			RegionProfile profile = picked.get(i);
			boolean calm = profile.calmShare() != null && !profile.isMostlyCrowded();
			String line = CardLineTemplate.line(profile.region(), interest, calm, i);
			cards.add(new RegionCard(profile.region(), line, profile.calmShare(),
					profile.calmObservations(), profile.observations(), profile.forecastSize()));
		}
		return List.copyOf(cards);
	}
}
