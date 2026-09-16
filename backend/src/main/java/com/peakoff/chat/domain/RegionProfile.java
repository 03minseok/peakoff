package com.peakoff.chat.domain;

import java.util.Map;
import java.util.Objects;

import com.peakoff.place.domain.SupportedRegion;

/**
 * 지역 하나를 챗봇이 고르는 데 필요한 것만 담은 요약.
 *
 * <h2>숫자가 둘이고, 하는 일이 다르다</h2>
 * <ul>
 *   <li>{@code shares} — 관심사별 <b>몫</b>. 후보를 <b>거르는</b> 데만 쓴다</li>
 *   <li>{@code calmShare} — 창 안의 예측 중 <b>붐비지 않는(보통+한적) 관측의 비율</b>. 통을 <b>자르는</b> 데 쓴다</li>
 * </ul>
 * 둘을 곱하거나 더해 하나로 만들지 않는다.
 *
 * <h2>⚠️ 왜 평균이 아니라 비율인가 (2026-09-05 실측)</h2>
 * 지역 평균 한적도는 11곳이 전부 48~63으로 "보통"이라 지역이 갈리지 않았다. 표본을 늘릴수록 평균은 좁아진다.
 * 그래서 <b>이미 있는 등급 경계를 넘는 관측이 몇 할인지</b>를 센다. 새 척도가 아니다.
 *
 * <h2>왜 "한적 비율"에서 "붐비지 않음 비율"로 바꿨나 (2026-09-15)</h2>
 * 과제가 피하려는 것은 붐빔이지 보통이 아니다. 그리고 정작 중요한 기간에 한적 비율은 쓸모가 없었다 —
 * 주말에는 열 곳이 전부 7~18%라 순위가 사실상 무작위였다. 붐비지 않음 비율은 같은 주말에 36~64%로 갈린다
 * (스냅샷 2026-09-14). 평소 기간에는 폭이 좁아지지만(30일 63~79%) 카드는 지역끼리 <b>차이를 보이는</b>
 * 자리가 아니라 <b>사람이 덜 몰리는 곳으로 보내는</b> 자리라 괜찮다. 그래서 카드에 이 숫자를 적지 않는다.
 * 세는 경계만 65에서 35로 내려왔다({@code CongestionLevel.MODERATE_THRESHOLD}).
 *
 * @param region       어느 지역
 * @param shares       관심사 → 그 분류가 지역 카탈로그에서 차지하는 몫 (0~1)
 * @param calmShare    창 안의 예측 중 붐비지 않는(한적도 35 이상) 관측의 비율 (0~100). 자료가 없으면 {@code null}
 * @param forecastSize 창 안에 예측이 있는 관광지 수. 개발용 확인 경로가 모수를 보이는 데 쓴다
 * @param calmObservations 붐비지 않는 관측 수(분자). 게이지 말풍선이 "100/160"으로 보인다(2026-09-16). 자료가 없으면 {@code null}
 * @param observations     창 안 관측 수 전체(분모, 장소 × 날짜). 자료가 없으면 {@code null}
 */
public record RegionProfile(
		SupportedRegion region,
		Map<Interest, Double> shares,
		Integer calmShare,
		int forecastSize,
		Integer calmObservations,
		Integer observations) {

	/** 관측 수 없이 만든다. 시험과 개발용 확인 경로가 쓴다 — 비율만 있으면 판단에는 충분하다. */
	public RegionProfile(SupportedRegion region, Map<Interest, Double> shares, Integer calmShare, int forecastSize) {
		this(region, shares, calmShare, forecastSize, null, null);
	}

	/**
	 * "붐비는 관측이 과반인가"를 가르는 선. <b>과반</b>이라는 뜻 말고 다른 근거를 두지 않는다 —
	 * 스냅샷 하나로 60·65 같은 값을 고르면 임의값이 된다(2026-09-15에 40% 경계를 걷어낸 이유).
	 * 카드 둘이 모두 과반 붐빔이면 챗봇이 "날짜를 옮겨 보라"고 먼저 말한다.
	 *
	 * <p>⚠️ <b>줄 세우기·거르기에는 쓰지 않는다.</b> 문구를 고르는 값이다.
	 */
	public static final int CALM_MAJORITY = 50;

	public RegionProfile {
		Objects.requireNonNull(region, "지역은 필수입니다.");
		shares = Map.copyOf(shares);
	}

	/** 그 관심사가 이 지역에서 차지하는 몫. {@link Interest#NONE}이나 자료가 없는 분류는 0이다. */
	public double shareOf(Interest interest) {
		return shares.getOrDefault(interest, 0.0);
	}

	/** 줄 세울 수 있는 지역인가. 예측 자료가 없으면 그 기간을 말할 수 없어 후보에서 뺀다. */
	public boolean isRankable() {
		return calmShare != null;
	}

	/** 그 기간에 붐비는 관측이 과반인가. 자료가 없으면 거짓이다 — 모르는 것을 붐빈다고 하지 않는다. */
	public boolean isMostlyCrowded() {
		return calmShare != null && calmShare < CALM_MAJORITY;
	}
}
