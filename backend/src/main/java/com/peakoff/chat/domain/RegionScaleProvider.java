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
 *   <li>{@link #largest} — <b>카드 1에서</b> 비울 지역(2026-09-16 S1 이전에는 두 카드 모두). 카드 2는 체급을 보지 않는다</li>
 *   <li>{@link #basisMonth} — 그 값이 어느 달의 실적인지. 응답의 기록용({@code visitorBasis}) — 화면은 읽지 않는다</li>
 * </ul>
 * ⚠️ 카드 문장에는 방문 규모를 적지 않는다(2026-09-16, 사용자 결정). 한때 "N월 방문 규모가 작은 편" 줄이 있었다.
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
	 * 체급을 낸 달력월. 자료가 없으면 빈 값.
	 *
	 * <p>방문자 수는 한 달쯤 늦게 들어오는 과거 실적이라 "최근"이라 부르면 거짓이 된다(2026-09-16).
	 */
	Optional<YearMonth> basisMonth();

	/** 체급을 모르는 상태. 목업과 시험이 쓴다. */
	RegionScaleProvider NONE = new RegionScaleProvider() {
		@Override
		public Set<SupportedRegion> largest(int count) {
			return Set.of();
		}

		@Override
		public Optional<YearMonth> basisMonth() {
			return Optional.empty();
		}
	};
}
