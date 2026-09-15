package com.peakoff.analytics.domain;

/**
 * 관리자 통계를 위해 남기는 사용 기록의 종류.
 *
 * <p>노출과 수락이 짝을 이룬다. 노출은 서버가 답을 만들 때 스스로 남기고,
 * 수락은 화면이 사용자가 고른 뒤 보내 온다({@code POST /api/events}). 둘은
 * {@code recommendationId}로 이어진다.
 */
public enum UsageEventType {

	/** 코스 진단 한 번. 칸 수와 못 매긴 이유별 수를 함께 남긴다 */
	DIAGNOSED,

	/** PLACE OFF 시트가 열려 답이 나갔다. 상태(추천됨·이미 한적·후보 없음 …) 한 줄 */
	PLACE_OFF_OPENED,

	/** PLACE OFF 카드 한 장. 뜬 카드마다 한 줄 — 분산(어느 곳이 얼마나 자주 뜨나)은 이 줄로 센다 */
	PLACE_OFF_SHOWN,

	/** 사용자가 그 카드로 자리를 바꿨다 */
	PLACE_OFF_ACCEPTED,

	/** TIME OFF 답이 나갔다. 상태와 최선 개선폭 */
	TIME_OFF_OPENED,

	/** 사용자가 날짜를 옮겼다. 며칠 옮겼는지 */
	TIME_OFF_ACCEPTED,

	/** 챗봇에 물었다. 답의 상태만(질문 내용은 남기지 않는다) */
	CHAT_ASKED;

	/** 화면이 보내 올 수 있는 종류. 나머지는 서버만 남긴다 — 화면이 노출을 지어내지 못하게 */
	public boolean reportableByClient() {
		return this == PLACE_OFF_ACCEPTED || this == TIME_OFF_ACCEPTED;
	}
}
