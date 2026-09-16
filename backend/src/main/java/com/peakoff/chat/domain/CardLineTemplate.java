package com.peakoff.chat.domain;

import java.time.YearMonth;

/**
 * 카드 문장의 서버 템플릿. LLM이 없거나 그 문장이 검증에 걸리면 이것이 자리를 지킨다.
 *
 * <h2>숫자 없이 사실만 말한다 (2026-09-15)</h2>
 * 카드의 목표는 지역끼리 차이를 보이는 것이 아니라 <b>사람이 덜 몰리는 지역으로 보내는 것</b>이다.
 * "붐비지 않음 75%" 같은 숫자는 사용자가 읽지 못한다 — 무엇의 75%인지, 좋은 값인지 알 수 없고
 * 30일 기준 열 곳이 전부 63~79%라 정보도 없다. 그래서 줄이 둘이고 둘 다 <b>확인한 사실</b>이다.
 * <ol>
 *   <li>관심사 사실 — "바닷가·물가 명소가 많아요" (그 분류의 몫이 중앙값 이상이라 통과한 지역이다)</li>
 *   <li>방문 규모 사실 — {@link #fewVisitorsLine} (공사 방문자 수가 중앙값 아래인 지역만)</li>
 * </ol>
 * 예전의 "평소보다 한적한 곳이 많은(많지는 않은) 편이에요"와 그 40% 경계는 걷어냈다. 스냅샷 하나로 고른
 * 경계라 근거가 약했고, 붐비는 기간은 카드가 아니라 챗봇의 앞말이 알린다({@code RegionProfile#CALM_MAJORITY}).
 */
public final class CardLineTemplate {

	/** 기준월을 모를 때의 방문 규모 줄. 어느 달인지 말할 수 없으면 "최근"이라 지어 말하지 않고 달을 뺀다. */
	static final String FEW_VISITORS_UNDATED = "방문 규모가 작은 편인 지역이에요";

	private CardLineTemplate() {
	}

	/**
	 * 방문 규모 줄. <b>공사 실측(기초지자체 방문자 수, 그 달력월 합)</b>이라 말할 수 있다.
	 * "작은 편"은 체급을 아는 지역들의 중앙값보다 작다는 뜻 이상을 말하지 않는다 — "사람이 적다"가 아니다.
	 *
	 * <h3>⚠️ "최근 4주"라 부르지 않는다 (2026-09-16)</h3>
	 * 방문자 수는 한 달쯤 늦게 들어오는 과거 실적이다. 챗봇의 앞말은 <b>물어본 미래 기간</b>을 말하는데
	 * 바로 아래 카드가 "최근"이라고 과거를 말하면 시제가 섞이고, 그 "최근"조차 사실은 5~8주 전이었다.
	 * 그래서 자료의 기준월을 그대로 적는다 — "8월 방문 규모가 작은 편인 지역이에요".
	 *
	 * @param month 방문자 수를 낸 달력월. 모르면 {@code null} — 그때는 달을 뺀 문장이다
	 */
	public static String fewVisitorsLine(YearMonth month) {
		if (month == null) {
			return FEW_VISITORS_UNDATED;
		}
		return "%d월 방문 규모가 작은 편인 지역이에요".formatted(month.getMonthValue());
	}

	/**
	 * 관심사 사실과 방문 규모 사실을 <b>한 문장</b>으로 — "바닷가·물가 명소가 많고, 7월 방문 규모도 작은 편이에요".
	 *
	 * <p>두 줄로 따로 세우면 별개의 말처럼 읽히고 카드가 길어진다(2026-09-16, 사용자 결정). 두 사실은 같은
	 * 지역을 고른 이유이니 한 호흡으로 잇는다. 관심사가 없으면 규모 줄({@link #fewVisitorsLine})만 선다.
	 *
	 * @param month 방문자 수의 기준월. 모르면 {@code null} — 달을 뺀 문장
	 */
	public static String combinedLine(Interest interest, YearMonth month) {
		String noun = interest.noun();
		String scale = month == null ? "방문 규모도 작은 편이에요" : "%d월 방문 규모도 작은 편이에요".formatted(month.getMonthValue());
		return "%s%s 많고, %s".formatted(noun, subjectParticle(noun), scale);
	}

	/** 관심사 사실 한 줄. 관심사가 없으면 {@code null} — 말할 사실이 없는 줄을 지어 채우지 않는다. */
	public static String interestLine(Interest interest) {
		if (interest == null || !interest.filtersRegions()) {
			return null;
		}
		String noun = interest.noun();
		return "%s%s 많아요".formatted(noun, subjectParticle(noun));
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
