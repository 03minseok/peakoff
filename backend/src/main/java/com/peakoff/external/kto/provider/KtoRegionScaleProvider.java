package com.peakoff.external.kto.provider;

import java.util.Comparator;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

import com.peakoff.chat.domain.RegionScaleProvider;
import com.peakoff.external.kto.client.KtoVisitorClient;
import com.peakoff.external.kto.support.KtoApiException;
import com.peakoff.place.domain.SupportedRegion;

/**
 * 공사 방문자 수로 지역 체급을 답한다. 실데이터 모드에서만 뜬다 — 목업에서는 빈이 없어
 * {@link RegionScaleProvider#NONE}이 자리를 지킨다({@code RegionChatPicker}의 생성자).
 *
 * <p>공사에 닿지 못하면 <b>빈 집합</b>이다. 챗봇은 그때 체급 없이 예전처럼 고른다 — 지역 카드가
 * 방문자 수 API 하나 때문에 통째로 죽으면 안 된다.
 *
 * <p>롤백: {@code peakoff.region-scale.enabled=false}({@code PEAKOFF_REGION_SCALE_ENABLED}).
 */
@Component
@ConditionalOnProperty(name = "peakoff.kto.congestion", havingValue = "real")
public class KtoRegionScaleProvider implements RegionScaleProvider {

	private static final Logger log = LoggerFactory.getLogger(KtoRegionScaleProvider.class);

	private final KtoVisitorClient client;
	private final boolean enabled;

	public KtoRegionScaleProvider(KtoVisitorClient client,
			@Value("${peakoff.region-scale.enabled:true}") boolean enabled) {
		this.client = client;
		this.enabled = enabled;
		if (!enabled) {
			log.info("지역 체급이 꺼져 있습니다(peakoff.region-scale.enabled=false). 챗봇은 체급을 보지 않습니다.");
		}
	}

	@Override
	public Set<SupportedRegion> largest(int count) {
		if (!enabled || count < 1) {
			return Set.of();
		}
		Map<SupportedRegion, Double> visitors;
		try {
			visitors = client.recentVisitors();
		}
		catch (KtoApiException e) {
			log.warn("지역 방문자 수를 받지 못해 이번에는 체급을 보지 않습니다. {}", e.getMessage());
			return Set.of();
		}
		return visitors.entrySet().stream()
				.sorted(Map.Entry.<SupportedRegion, Double>comparingByValue(Comparator.reverseOrder()))
				.limit(count)
				.map(Map.Entry::getKey)
				.collect(Collectors.toUnmodifiableSet());
	}
}
