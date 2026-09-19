package com.peakoff.chat.domain;

/**
 * 질문에 실린 조건 중 <b>우리 자료로는 가릴 수 없는 것</b>의 종류 (2026-09-20).
 *
 * <h3>왜 있나</h3>
 * "여자친구랑 가기 좋은 곳" · "화장실 많은 여행지" 같은 질문에 챗봇은 조건을 <b>조용히 무시하고</b>
 * 한적한 지역 카드를 내주고 있었다. 사용자는 그것을 "여자친구랑 가기 좋다고 골라 준 곳"으로 읽는다 —
 * 계산하지 않은 것을 말한 셈이다. 같은 부류인데 "주차 편한 여행지"는 답하고 "화장실 많은 여행지"는
 * 관련 없는 질문으로 거절하는 들쭉날쭉도 있었다(실측 12문장).
 *
 * <h3>무엇을 하나</h3>
 * 조건에 답을 끼워 맞추지 않는다 — "비 오는 날 → 실내 문화시설" 같은 연결은 우리가 계산한 적 없는
 * 판단이다. 대신 <b>무엇을 못 가리는지 말하고, 물을 수 있는 방식을 알려 준다.</b> 지역 카드는 내지 않는다
 * (사용자 결정 2026-09-20: 딴소리에 지역을 답하지 않는다).
 *
 * <h3>왜 enum인가</h3>
 * {@link Interest}와 같은 이유다. LLM이 고를 수 있는 값을 우리가 먼저 닫아 두면 모델이 하는 일은
 * <b>고르기</b>뿐이고, 사용자에게 나가는 문장은 전부 여기 적힌 것이다 — 모델이 쓴 글자는 화면에 닿지 않는다.
 *
 * <p>⚠️ 관심사나 기간이 <b>함께</b> 읽힌 질문("여자친구랑 다음 주말 바다")은 물을 수 있는 부분이 있으므로
 * 카드로 답한다. 그때는 {@link #caveat()} 한 줄이 앞에 선다 — 그 가름은 {@code RegionChatService}가 한다.
 */
public enum AskedCondition {

	/** 누구와 가는지. 여자친구 · 부모님 · 아이 · 혼자 · 반려견 */
	COMPANION("누구와 가는지에 맞춰 고르는 건 아직 못 해요.", "누구와 가는지는 아직 반영하지 못했어요."),

	/** 시설 · 편의. 화장실 · 주차 · 휠체어 · 와이파이 */
	FACILITY("화장실이나 주차 같은 시설 정보는 제가 가진 자료에 없어요.", "시설 정보는 아직 반영하지 못했어요."),

	/** 날씨. 비 오는 날 · 더울 때 */
	WEATHER("날씨에 맞춰 고르는 건 아직 못 해요.", "날씨는 아직 반영하지 못했어요."),

	/** 비용. 가성비 · 저렴한 */
	BUDGET("비용에 맞춰 고르는 건 아직 못 해요.", "비용은 아직 반영하지 못했어요."),

	/** 분위기. 인스타 감성 · 로맨틱 · 힐링 */
	MOOD("분위기에 맞춰 고르는 건 아직 못 해요.", "분위기는 아직 반영하지 못했어요."),

	/**
	 * 특정 지역을 지목했다. "경주 어때?" · "제주 말고".
	 *
	 * <p>지역 이름에서 관심사를 끌어내지 않는다 — 실측에서 모델이 "경주"를 역사로 읽어, 경주를 물은 사람에게
	 * 다른 지역의 역사 카드를 내주고 있었다. 그 연결은 모델의 추론이지 우리 계산이 아니다.
	 */
	REGION("특정 지역이 어떤지는 제가 평가하지 못해요. 가실 곳이 정해졌다면 '코스 짜기'에서 날짜별 한적도를 볼 수 있어요.",
			"특정 지역에 대한 평가는 하지 못했어요."),

	/** 가릴 수 없는 조건이 없다. 대부분의 질문이 여기다 */
	NONE("", "");

	/**
	 * 어떻게 물으면 되는지. 모든 조건이 같은 말로 끝난다 — 예시는 챗봇 예시 칩과 같은 문장이라
	 * 그대로 치면 답이 나온다는 것이 보장된다.
	 *
	 * <p>⚠️ "물어봐 주시겠어요?"였다가 "물어봐 주세요."로 바꿨다(2026-09-20, 사용자 결정) — 되묻는 말은
	 * 답을 요구하는 것처럼 읽혀 강요로 느껴진다. 방법을 알려 주고 물러나면 된다.
	 */
	private static final String HOW_TO_ASK =
			"\"한적한 바다 여행지 없나요?\"나 \"다음 주엔 어디가 여유로워요?\"처럼 관심사나 시기로 물어봐 주세요.";

	private final String cannot;
	private final String caveat;

	AskedCondition(String cannot, String caveat) {
		this.cannot = cannot;
		this.caveat = caveat;
	}

	/** 가릴 수 없는 조건이 실려 있는가 */
	public boolean isUnsupported() {
		return this != NONE;
	}

	/**
	 * 카드를 내지 않을 때의 답 전체. 못 하는 것을 말하고 물을 방법을 알려 준다.
	 * {@link #NONE}이면 {@code null} — 할 말이 없다.
	 */
	public String notice() {
		return isUnsupported() ? cannot + "\n" + HOW_TO_ASK : null;
	}

	/**
	 * 카드와 함께 나갈 때 앞에 서는 한 줄. 관심사나 기간은 읽혀 답은 하지만, 이 조건은 빠졌다는 사실만 말한다.
	 * {@link #NONE}이면 {@code null}.
	 */
	public String caveat() {
		return isUnsupported() ? caveat : null;
	}

	/** LLM 프롬프트에 적을 목록. {@link Interest#promptOptions()}와 같은 생각 — 코드와 프롬프트가 갈라지지 않게 */
	public static String promptOptions() {
		return """
				COMPANION(누구와 가는지: 여자친구·부모님·아이·혼자·반려견), \
				FACILITY(시설·편의: 화장실·주차·휠체어·와이파이), \
				WEATHER(날씨: 비 오는 날·더울 때), \
				BUDGET(비용: 가성비·저렴한), \
				MOOD(분위기: 인스타 감성·로맨틱·힐링), \
				REGION(특정 지역이나 장소를 지목: "경주 어때?"·"제주 말고")""";
	}

	/** 이름으로 찾는다. 모르는 값은 {@link #NONE} — {@link Interest#of}와 같은 태도다 */
	public static AskedCondition of(String name) {
		if (name == null || name.isBlank()) {
			return NONE;
		}
		for (AskedCondition condition : values()) {
			if (condition.name().equalsIgnoreCase(name.trim())) {
				return condition;
			}
		}
		return NONE;
	}
}
