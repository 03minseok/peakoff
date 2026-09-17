package com.peakoff.recommendation.domain;

/**
 * 규모 역전 방지 관문(B2). <b>소형 원래 장소 → 대형 후보</b>만 막는다.
 *
 * <h3>왜 이것만 막는가</h3>
 * 처음에는 "후보 등급이 원래 장소보다 높으면" 전부 막는 안(B)을 쟀다. 효과는 컸지만
 * 중형→대형, 소형→중형까지 막으면 후보의 14%가 빠진다. 과제가 겨누는 것은
 * <b>명백한 역전</b> — 작은 곳 자리에 대표 관광지를 밀어 넣는 것 — 이라 그 한 칸만 막는다.
 *
 * <h3>순서</h3>
 * 분류·거리·그날 자료 확인 <b>뒤</b>, 개선폭(+10) 확인 <b>앞</b>이다. 서로 독립인 거르기라
 * 어디 두어도 남는 후보는 같지만, 관문에 걸린 후보는 "개선폭을 따져 본 후보"에 세지 않는다.
 *
 * <h3>실측 (2026-09-14, 10개 지역 붐빔 요청 9,349개 × 40번 뽑기)</h3>
 * 소형→대형 노출 28,536회(2.8%) → 0 · 후보 3곳 충족 87.8% → 87.5%(27건) · 추천 고유 장소 824 → 826 ·
 * 1위 고정률 최대 +0.6%p. 자세한 표는 {@code analysis/place-scale/b2-runs/20260914_234313}에 있다.
 *
 * <p>규칙이 한 줄이라 {@code static}으로 둔다. 상태도 설정도 없다 — 등급이 어디서 오는지는
 * {@link ScaleGradeProvider}의 일이고, 관문은 두 등급만 본다.
 */
public final class ScaleGate {

	private ScaleGate() {
	}

	/**
	 * 이 후보를 빼야 하는가.
	 *
	 * <p>둘 중 하나라도 {@link ScaleGrade#UNKNOWN}이면 거짓이다 — 모르는 것을 근거로 막지 않는다.
	 */
	public static boolean blocks(ScaleGrade origin, ScaleGrade candidate) {
		return origin == ScaleGrade.SMALL && candidate == ScaleGrade.LARGE;
	}
}
