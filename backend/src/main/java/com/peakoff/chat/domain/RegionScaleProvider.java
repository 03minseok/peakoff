package com.peakoff.chat.domain;

import java.time.YearMonth;
import java.util.Optional;
import java.util.Set;

import com.peakoff.place.domain.SupportedRegion;

/**
 * 지역의 <b>체급</b> — 최근 방문 규모.
 *
 * <p>챗봇의 목표는 지역끼리 차이를 보이는 것이 아니라 <b>사람이 덜 몰리는 지역으로 보내는 것</b>이다.
 * 붐비지 않음 비율은 관광지마다 자기 평소 대비를 센 상대값이라 원래 사람이 몰리는 지역도 자기 비수기면
 * 통에 든다. 그래서 체급을 두 곳에 쓴다({@link RegionChatPicker} · {@link RegionCards}).
 * <ul>
 *   <li>{@link #largest} — 두 카드 모두에서 비울 지역</li>
 *   <li>{@link #smallerHalf} — 카드가 "N월 방문 규모가 작은 편"이라고 말해도 되는 지역</li>
 *   <li>{@link #basisMonth} — 그 N월. 카드와 출처 줄이 <b>어느 달의 실적인지</b> 말하는 데 쓴다</li>
 * </ul>
 *
 * <p>체급은 <b>공사 OpenAPI의 기초지자체 방문자 수</b>(이동통신 기반 추정, 과거 실적)에서 온다 —
 * PLACE OFF의 장소 규모(데이터랩 검색순위 파일)와는 자료도 단위도 다르다. 점수에 넣지 않는다.
 *
 * <p>자료가 없으면 둘 다 빈 집합이다. 그때 챗봇은 체급을 보지 않는다 — 없는 값으로 막거나 말하지 않는다.
 */
public interface RegionScaleProvider {

	/** 최근 방문 규모 상위 {@code count}곳. 자료가 없으면 빈 집합. */
	Set<SupportedRegion> largest(int count);

	/**
	 * 최근 방문 규모가 체급을 아는 지역들의 <b>중앙값보다 작은</b> 지역. 자료가 없으면 빈 집합.
	 *
	 * <p>중앙값은 관심사 필터가 이미 쓰는 기준이라 새 경계가 아니다. "적은 편"은 이 뜻 이상을 말하지 않는다.
	 */
	Set<SupportedRegion> smallerHalf();

	/**
	 * 체급을 낸 달력월. 자료가 없으면 빈 값.
	 *
	 * <p>방문자 수는 한 달쯤 늦게 들어오는 과거 실적이라 "최근"이라 부르면 거짓이 된다(2026-09-16).
	 * 카드는 이 달을 그대로 적는다 — "8월 방문 규모가 작은 편인 지역이에요".
	 */
	Optional<YearMonth> basisMonth();

	/** 체급을 모르는 상태. 목업과 시험이 쓴다. */
	RegionScaleProvider NONE = new RegionScaleProvider() {
		@Override
		public Set<SupportedRegion> largest(int count) {
			return Set.of();
		}

		@Override
		public Set<SupportedRegion> smallerHalf() {
			return Set.of();
		}

		@Override
		public Optional<YearMonth> basisMonth() {
			return Optional.empty();
		}
	};
}
