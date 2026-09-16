package com.peakoff.external.kto.provider;

import java.time.YearMonth;
import java.util.Comparator;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.stream.Collectors;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

import com.peakoff.chat.domain.RegionScaleProvider;
import com.peakoff.external.kto.client.KtoVisitorClient;
import com.peakoff.external.kto.client.KtoVisitorClient.VisitorTable;
import com.peakoff.external.kto.support.KtoApiException;
import com.peakoff.place.domain.SupportedRegion;

/**
 * 공사 방문자 수로 지역 체급을 답한다. 실데이터 모드에서만 뜬다 — 목업에서는 빈이 없어
 * {@link RegionScaleProvider#NONE}이 자리를 지킨다.
 *
 * <p>공사에 닿지 못하면 <b>빈 집합</b>이다. 챗봇은 그때 체급 없이 고른다 — 지역 카드가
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
		if (count < 1) {
			return Set.of();
		}
		return visitors().entrySet().stream()
				.sorted(Map.Entry.<SupportedRegion, Double>comparingByValue(Comparator.reverseOrder()))
				.limit(count)
				.map(Map.Entry::getKey)
				.collect(Collectors.toUnmodifiableSet());
	}

	@Override
	public Set<SupportedRegion> smallerHalf() {
		Map<SupportedRegion, Double> visitors = visitors();
		if (visitors.size() < 2) {
			return Set.of();
		}
		double median = median(visitors.values().stream().mapToDouble(Double::doubleValue).sorted().toArray());
		return visitors.entrySet().stream()
				.filter(entry -> entry.getValue() < median)
				.map(Map.Entry::getKey)
				.collect(Collectors.toUnmodifiableSet());
	}

	@Override
	public Optional<YearMonth> basisMonth() {
		return Optional.ofNullable(table().month());
	}

	/** 짝수 개면 가운데 둘의 평균. 관심사 필터의 중앙값과 같은 규칙이다. */
	static double median(double[] sorted) {
		int middle = sorted.length / 2;
		return sorted.length % 2 == 1 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
	}

	private Map<SupportedRegion, Double> visitors() {
		return table().visitors();
	}

	private VisitorTable table() {
		if (!enabled) {
			return VisitorTable.EMPTY;
		}
		try {
			return client.recentVisitors();
		}
		catch (KtoApiException e) {
			log.warn("지역 방문자 수를 받지 못해 이번에는 체급을 보지 않습니다. {}", e.getMessage());
			return VisitorTable.EMPTY;
		}
	}
}
