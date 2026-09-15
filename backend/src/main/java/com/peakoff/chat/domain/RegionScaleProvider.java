package com.peakoff.chat.domain;

import java.util.Set;

import com.peakoff.place.domain.SupportedRegion;

/**
 * 지역의 <b>체급</b> — 최근 방문 규모가 가장 큰 지역이 어디인지.
 *
 * <p>챗봇 카드가 보는 한적 비율은 관광지마다 자기 최성수기=100인 상대값을 센 것이라,
 * 원래 사람이 몰리는 지역도 자기 비수기면 "한적한 곳이 많은 편"으로 뽑힌다. 그 지역으로
 * 사람을 보내는 것은 지역 오버투어리즘 과제와 어긋나므로, <b>둘째 카드는 체급 상위 지역을 비운다</b>
 * ({@link RegionChatPicker}). 실측(analysis/region-scale/RESULTS.md): 상위 3곳 카드 21.3% → 10.7%,
 * 카드의 한적 비율은 오히려 34.2 → 35.6.
 *
 * <p>체급은 <b>공사 OpenAPI의 기초지자체 방문자 수</b>(이동통신 기반 추정, 과거 실적)에서 온다 —
 * PLACE OFF의 장소 규모(데이터랩 검색순위 파일)와는 자료도 단위도 다르다.
 * 점수에 넣지 않고 <b>자리 하나의 조건</b>으로만 쓴다.
 *
 * <p>자료가 없으면 빈 집합이다. 그때 챗봇은 예전처럼 체급을 보지 않는다 — 없는 값으로 막지 않는다.
 */
public interface RegionScaleProvider {

	/** 최근 방문 규모 상위 {@code count}곳. 자료가 없으면 빈 집합. */
	Set<SupportedRegion> largest(int count);

	/** 체급을 모르는 상태. 목업과 시험이 쓴다. */
	RegionScaleProvider NONE = count -> Set.of();
}
