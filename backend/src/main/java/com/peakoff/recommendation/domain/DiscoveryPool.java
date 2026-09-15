package com.peakoff.recommendation.domain;

/**
 * 어떤 장소가 <b>발견 슬롯의 후보인가</b>.
 *
 * <p>PLACE OFF 2+1(2026-09-15): 대안 3장 중 마지막 한 장을 <b>집중률 예측이 없는 작은 곳</b>으로
 * 바꾼다. 예측이 없는 장소는 한적도를 매길 수 없어 지금까지 어떤 추천에도 오르지 못했다 —
 * 사용자가 직접 검색하지 않는 한 영영 보이지 않는 곳들이다.
 *
 * <p>후보 자격은 서비스 밖에서 정한다(지금은 데이터랩 검색순위로 만든 리소스 표 —
 * 예측 없음 AND 지역 안 검색량이 중형 하한 미만). 서비스는 <b>"후보인가 아닌가"만</b> 안다.
 * 검색건수도 순위도 들고 있지 않다. 한적도·추천도와 섞일 값이 아예 없다.
 *
 * <p>{@link ScaleGradeProvider}와 따로 둔 이유: 등급표는 관문(막는 쪽)이고 이것은 후보(올리는 쪽)다.
 * 같은 파일에서 읽더라도 하는 일이 반대라 한 인터페이스에 묶으면 서로의 스위치가 얽힌다.
 */
public interface DiscoveryPool {

	boolean contains(String placeId);

	/** 발견 후보가 하나도 없는 상태. 목업과 시험이 쓴다. */
	DiscoveryPool NONE = placeId -> false;
}
