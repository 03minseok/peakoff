package com.peakoff.external.kto.client;

import java.time.Clock;
import java.time.Duration;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;

import com.fasterxml.jackson.databind.JsonNode;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import com.peakoff.external.kto.support.KtoApiCaller;
import com.peakoff.external.kto.support.TtlCache;
import com.peakoff.place.domain.SupportedRegion;

/**
 * 공사 관광빅데이터 정보서비스 — <b>기초지자체 방문자 수</b>(이동통신 기반 추정, 일 단위).
 *
 * <h3>무엇에 쓰나</h3>
 * 챗봇이 지역을 고를 때 <b>체급</b>(최근 방문 규모)을 본다({@code RegionScaleProvider}).
 * 이 자료는 <b>과거 실적</b>이다 — 최신 값이 조회일보다 한 달쯤 늦게 들어온다. 그래서
 * "이번 주 어디가 붐비나"에는 쓰지 않고, 최근 {@value #DAYS}일 합계로 <b>지역의 크기</b>만 잰다.
 * 실측(2026-09-15)에서 상위 3곳(제주시·서귀포·경주)은 13개월 내내 같았다.
 *
 * <h3>한 번에 전국이 온다</h3>
 * 지역 파라미터가 없어 응답이 전국 시군구 × 3(현지인·외지인·외국인) × 날짜다 — 하루 807행.
 * {@value #DAYS}일이면 세 페이지쯤이라 페이지를 돈다. 캐시는 하루다(자료가 일 단위로 늘 뿐이라
 * 더 자주 물을 이유가 없다). 실패하면 {@link TtlCache}가 옛 값(최대 사흘)으로 버티고, 그것도 없으면
 * 빈 표가 나가 챗봇이 체급 없이 돈다.
 *
 * <h3>현지인은 빼고 센다</h3>
 * 현지인({@code touDivCd=1})은 관광 방문이 아니다 — 충주·춘천은 현지인이 외지인보다 많다.
 * 외지인(2) + 외국인(3)만 더한다.
 */
@Component
public class KtoVisitorClient {

	private static final Logger log = LoggerFactory.getLogger(KtoVisitorClient.class);

	private static final String PATH = "/B551011/DataLabService/locgoRegnVisitrDDList";
	private static final int MAX_ROWS = 10_000;
	/** 한 번에 넘길 최대 페이지. 28일 × 807행 ≈ 2.3만이라 셋이면 되고, 자료가 늘어도 다섯을 넘기지 않는다. */
	private static final int MAX_PAGES = 5;
	/** 체급을 재는 창. 응답에 있는 가장 최근 날짜부터 거꾸로 이만큼. */
	static final int DAYS = 28;
	/** 자료가 한 달쯤 늦으므로 창보다 넉넉히 거슬러 묻는다. */
	private static final int LOOKBACK_DAYS = 70;
	private static final DateTimeFormatter YMD = DateTimeFormatter.ofPattern("yyyyMMdd");
	private static final Set<String> COUNTED_DIVISIONS = Set.of("2", "3");
	private static final String CACHE_KEY = "all";

	private final KtoApiCaller caller;
	private final Clock clock;
	private final TtlCache<Map<SupportedRegion, Double>> cache;

	public KtoVisitorClient(KtoApiCaller caller, Clock clock) {
		this.caller = caller;
		this.clock = clock;
		// 빈 표는 옛 값을 밀어내지 못한다 — 다른 캐시와 같은 규칙이다.
		this.cache = new TtlCache<>(clock, Duration.ofHours(24), 1, table -> !table.isEmpty());
	}

	/** 지원 지역별 최근 {@value #DAYS}일 외지인+외국인 방문자 합. 자료가 없는 지역은 표에 없다. */
	public Map<SupportedRegion, Double> recentVisitors() {
		return cache.get(CACHE_KEY, key -> fetch());
	}

	private Map<SupportedRegion, Double> fetch() {
		LocalDate today = LocalDate.now(clock);
		Map<String, String> base = Map.of(
				"numOfRows", String.valueOf(MAX_ROWS),
				"startYmd", today.minusDays(LOOKBACK_DAYS).format(YMD),
				"endYmd", today.format(YMD));
		// (지역, 날짜) → 외지인+외국인. 날짜를 먼저 모아 두어야 "가장 최근 28일"을 자를 수 있다.
		Map<SupportedRegion, Map<String, Double>> daily = new HashMap<>();
		int received = 0;
		for (int page = 1; page <= MAX_PAGES; page++) {
			Map<String, String> params = new HashMap<>(base);
			params.put("pageNo", String.valueOf(page));
			JsonNode body = caller.body(PATH, params);
			JsonNode items = body.path("items").path("item");
			if (!items.isArray() || items.isEmpty()) {
				break;
			}
			received += items.size();
			items.forEach(row -> addRow(daily, row));
			if (received >= body.path("totalCount").asInt(0)) {
				break;
			}
		}
		Map<SupportedRegion, Double> table = aggregate(daily, DAYS);
		log.info("지역 방문자 수 조회 완료. 행 {}건 · 체급을 아는 지역 {}곳", received, table.size());
		return table;
	}

	private static void addRow(Map<SupportedRegion, Map<String, Double>> daily, JsonNode row) {
		if (!COUNTED_DIVISIONS.contains(row.path("touDivCd").asText(""))) {
			return;
		}
		String sigungu = row.path("signguCode").asText("");
		String date = row.path("baseYmd").asText("");
		double count = row.path("touNum").asDouble(Double.NaN);
		if (sigungu.length() < 5 || date.length() != 8 || Double.isNaN(count)) {
			return;
		}
		for (SupportedRegion region : SupportedRegion.values()) {
			if (region.toRegion().legalDongCode().startsWith(sigungu.substring(0, 5))) {
				daily.computeIfAbsent(region, r -> new HashMap<>()).merge(date, count, Double::sum);
				return;
			}
		}
	}

	/**
	 * 응답에 있는 가장 최근 {@code days}일만 더한다. 지역마다 날짜가 다르면 <b>전체에서 가장 최근 날짜</b>를
	 * 기준으로 같은 창을 쓴다 — 창이 어긋나면 체급이 아니라 자료 도착 순서를 견주게 된다.
	 */
	static Map<SupportedRegion, Double> aggregate(Map<SupportedRegion, Map<String, Double>> daily, int days) {
		TreeSet<String> dates = new TreeSet<>();
		daily.values().forEach(byDate -> dates.addAll(byDate.keySet()));
		if (dates.isEmpty()) {
			return Map.of();
		}
		List<String> window = dates.descendingSet().stream().limit(days).toList();
		Map<SupportedRegion, Double> table = new HashMap<>();
		daily.forEach((region, byDate) -> {
			double sum = window.stream().mapToDouble(date -> byDate.getOrDefault(date, 0.0)).sum();
			if (sum > 0) {
				table.put(region, sum);
			}
		});
		return Map.copyOf(table);
	}
}
