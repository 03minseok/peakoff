package com.peakoff.recommendation.domain;

/**
 * 장소의 규모 등급을 준다. <b>어디서 오는지는 구현이 정한다.</b>
 *
 * <p>지금은 한국관광 데이터랩 검색순위로 만든 등급표를 리소스에서 읽는다
 * ({@code ResourceScaleGradeProvider}). 장소 단위 검색량을 주는 공사 OpenAPI가 생기면
 * 그 구현으로 갈아끼운다 — 관문({@link ScaleGate})과 부르는 쪽은 그대로다.
 *
 * <p>모르는 장소에는 {@link ScaleGrade#UNKNOWN}을 돌려준다. 예외를 던지지 않는다 —
 * 등급을 모른다고 추천이 멈추면 안 된다.
 */
public interface ScaleGradeProvider {

	ScaleGrade gradeOf(String placeId);

	/** 아무 등급도 모르는 공급자. 관문이 늘 열려 있다. */
	ScaleGradeProvider NONE = placeId -> ScaleGrade.UNKNOWN;
}
