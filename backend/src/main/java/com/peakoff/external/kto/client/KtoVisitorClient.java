package com.peakoff.external.kto.client;

import java.time.Clock;
import java.time.Duration;
import java.time.LocalDate;
import java.time.YearMonth;
import java.time.format.DateTimeFormatter;
import java.util.HashMap;
import java.util.Map;
import java.util.Optional;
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
 * "이번 주 어디가 붐비나"에는 쓰지 않고, <b>가장 최근에 다 들어온 달력월</b>의 합계로 <b>지역의 크기</b>만 잰다.
 * 실측(2026-09-15)에서 상위 3곳(제주시·서귀포·경주)은 13개월 내내 같았다 — 월 단위로 재도 결과가 같다.
 *
 * <h3>왜 28일이 아니라 달력월인가 (2026-09-16)</h3>
 * 예전에는 응답의 마지막 날부터 거꾸로 28일을 더했다. 그 창은 7/19~8/15처럼 두 달에 걸치는데,
 * 카드는 그 값을 "최근 4주"라 불렀다 — 자료가 한 달 늦으니 <b>최근도 아니고</b>, 어느 달인지도 말할 수 없었다.
 * 달력월로 자르면 카드가 "8월 방문 규모"라고 <b>기준월을 그대로</b> 말할 수 있다({@link VisitorTable#month}).
 *
 * <h3>한 번에 전국이 온다</h3>
 * 지역 파라미터가 없어 응답이 전국 시군구 × 3(현지인·외지인·외국인) × 날짜다 — 하루 807행.
 * 두 달치면 다섯 페이지 안이라 페이지를 돈다. 캐시는 하루다(자료가 일 단위로 늘 뿐이라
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
	/** 한 번에 넘길 최대 페이지. 석 달 × 807행 ≈ 7.5만이라 여덟 장이면 되고, 그 이상은 받지 않는다. */
	private static final int MAX_PAGES = 10;
	/**
	 * 몇 달 전 1일부터 묻는가. 자료가 한 달쯤 늦으므로 <b>다 들어온 달이 하나는 있도록</b> 두 달 전 1일부터다 —
	 * 9/16에 물으면 7/1부터. 지연이 한 달이면 8월이, 더 늦으면 7월이 다 들어온 달이 된다.
	 */
	private static final int LOOKBACK_MONTHS = 2;
	private static final DateTimeFormatter YMD = DateTimeFormatter.ofPattern("yyyyMMdd");
	private static final Set<String> COUNTED_DIVISIONS = Set.of("2", "3");
	private static final String CACHE_KEY = "all";

	private final KtoApiCaller caller;
	private final Clock clock;
	/**
	 * 지역별 방문 규모와 <b>그 값이 어느 달의 것인지</b>.
	 *
	 * <p>표만 돌려주면 카드가 기준월을 말할 수 없다. 둘을 한 값으로 묶어야 "8월 방문 규모"라는 말과
	 * 그 숫자가 같은 자료에서 나온다.
	 *
	 * @param visitors 지역 → 그 달 외지인+외국인 합. 자료가 없는 지역은 표에 없다
	 * @param month    합을 낸 달력월
	 */
	public record VisitorTable(Map<SupportedRegion, Double> visitors, YearMonth month) {
		public static final VisitorTable EMPTY = new VisitorTable(Map.of(), null);

		public boolean isEmpty() {
			return visitors.isEmpty();
		}
	}

	private final TtlCache<VisitorTable> cache;

	public KtoVisitorClient(KtoApiCaller caller, Clock clock) {
		this.caller = caller;
		this.clock = clock;
		// 빈 표는 옛 값을 밀어내지 못한다 — 다른 캐시와 같은 규칙이다.
		this.cache = new TtlCache<>(clock, Duration.ofHours(24), 1, table -> !table.isEmpty());
	}

	/** 지원 지역별 <b>가장 최근에 다 들어온 달</b>의 외지인+외국인 방문자 합과 그 달. 자료가 없는 지역은 표에 없다. */
	public VisitorTable recentVisitors() {
		return cache.get(CACHE_KEY, key -> fetch());
	}

	private VisitorTable fetch() {
		LocalDate today = LocalDate.now(clock);
		Map<String, String> base = Map.of(
				"numOfRows", String.valueOf(MAX_ROWS),
				"startYmd", today.minusMonths(LOOKBACK_MONTHS).withDayOfMonth(1).format(YMD),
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
		VisitorTable table = aggregate(daily);
		log.info("지역 방문자 수 조회 완료. 행 {}건 · 기준월 {} · 체급을 아는 지역 {}곳",
				received, table.month(), table.visitors().size());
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
	 * <b>가장 최근에 다 들어온 달력월</b>의 합만 낸다. 지역마다 날짜가 다르면 <b>전체 응답에서</b> 달을 고른다 —
	 * 지역별로 달이 어긋나면 체급이 아니라 자료 도착 순서를 견주게 된다.
	 *
	 * <p>다 들어온 달이 하나도 없으면(자료가 통째로 늦어 이번 달 며칠만 있을 때) 가장 최근 달을 <b>있는 만큼</b> 더한다.
	 * 상위 3곳은 월별로 봐도 같았으므로 순위는 흔들리지 않고, 카드는 그 달 이름을 그대로 말한다.
	 */
	static VisitorTable aggregate(Map<SupportedRegion, Map<String, Double>> daily) {
		TreeSet<String> dates = new TreeSet<>();
		daily.values().forEach(byDate -> dates.addAll(byDate.keySet()));
		if (dates.isEmpty()) {
			return VisitorTable.EMPTY;
		}
		Optional<YearMonth> month = completeMonth(dates);
		YearMonth chosen = month.orElseGet(() -> YearMonth.from(LocalDate.parse(dates.last(), YMD)));
		String prefix = chosen.format(DateTimeFormatter.ofPattern("yyyyMM"));

		Map<SupportedRegion, Double> table = new HashMap<>();
		daily.forEach((region, byDate) -> {
			double sum = byDate.entrySet().stream()
					.filter(entry -> entry.getKey().startsWith(prefix))
					.mapToDouble(Map.Entry::getValue)
					.sum();
			if (sum > 0) {
				table.put(region, sum);
			}
		});
		return new VisitorTable(Map.copyOf(table), chosen);
	}

	/** 응답에 날짜가 하나도 빠지지 않은 가장 최근 달. 없으면 빈 값. */
	private static Optional<YearMonth> completeMonth(TreeSet<String> dates) {
		Map<YearMonth, Integer> daysPerMonth = new HashMap<>();
		for (String date : dates) {
			daysPerMonth.merge(YearMonth.from(LocalDate.parse(date, YMD)), 1, Integer::sum);
		}
		return daysPerMonth.entrySet().stream()
				.filter(entry -> entry.getValue() >= entry.getKey().lengthOfMonth())
				.map(Map.Entry::getKey)
				.max(YearMonth::compareTo);
	}
}
