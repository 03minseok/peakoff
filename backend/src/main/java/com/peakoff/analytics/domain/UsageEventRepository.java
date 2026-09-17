package com.peakoff.analytics.domain;

import java.time.Instant;
import java.util.List;

import org.springframework.data.jpa.repository.JpaRepository;

public interface UsageEventRepository extends JpaRepository<UsageEvent, Long> {

	/**
	 * 화면이 보내 온 수락이 <b>실제로 나간 추천</b>을 가리키는지 확인할 때 쓴다.
	 * 열린 엔드포인트라 아무 값이나 올 수 있다 — 짝이 없는 수락은 버린다.
	 */
	boolean existsByRecommendationIdAndTypeIn(String recommendationId, List<UsageEventType> types);

	/** 재배치 수락의 짝 — 그 답에 그 장소의 그 티켓(옮기기/맞바꾸기)이 실제로 실려 나갔는가 */
	boolean existsByRecommendationIdAndTypeAndPlaceIdAndSource(String recommendationId, UsageEventType type,
			String placeId, String source);

	/** 관리자 집계. 기간으로 한 번 읽어 메모리에서 센다 */
	List<UsageEvent> findByOccurredAtAfterOrderByOccurredAtAsc(Instant since);
}
