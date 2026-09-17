package com.peakoff.analytics.admin;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Function;
import java.util.stream.Collectors;

import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import com.peakoff.analytics.admin.AdminSummary.Bucket;
import com.peakoff.analytics.admin.AdminSummary.DailyCount;
import com.peakoff.analytics.admin.AdminSummary.Diagnosis;
import com.peakoff.analytics.admin.AdminSummary.Distribution;
import com.peakoff.analytics.admin.AdminSummary.Period;
import com.peakoff.analytics.admin.AdminSummary.PlaceCount;
import com.peakoff.analytics.admin.AdminSummary.PlaceOff;
import com.peakoff.analytics.admin.AdminSummary.RegionCoverage;
import com.peakoff.analytics.admin.AdminSummary.RegionDistribution;
import com.peakoff.analytics.admin.AdminSummary.Reschedule;
import com.peakoff.analytics.admin.AdminSummary.TimeOff;
import com.peakoff.analytics.admin.AdminSummary.Usage;
import com.peakoff.analytics.domain.UsageEvent;
import com.peakoff.analytics.domain.UsageEventRepository;
import com.peakoff.analytics.domain.UsageEventType;
import com.peakoff.course.domain.SavedCourseRepository;
import com.peakoff.place.domain.Place;
import com.peakoff.place.domain.PlaceProvider;

/**
 * 사용 기록을 세어 관리자 화면 한 장을 만든다.
 *
 * <h2>메모리에서 센다</h2>
 * 기간의 기록을 한 번 읽어 자바로 집계한다. 통계마다 쿼리를 두면 집계가 하나 늘 때마다
 * 레포지토리 메서드가 하나 늘고, 지금 규모(하루 수백 줄)에서는 한 번 읽는 쪽이 단순하다.
 * 기간 상한(365일)이 그 전제를 지킨다.
 *
 * <h2>노출과 수락을 잇는 법</h2>
 * 수락 기록에는 추천 id와 장소 id만 있다. 출처·자리·원래 장소는 같은 추천 id의 노출 기록에서
 * 찾는다 — 화면이 보내지 않게 한 것은 화면이 지어낼 수 없게 하려는 것이다.
 */
@Service
@RequiredArgsConstructor
public class AdminSummaryService {

	static final int TOP_PLACES = 20;
	static final String STATUS_RECOMMENDED = "RECOMMENDED";

	private final UsageEventRepository events;
	private final SavedCourseRepository courses;
	private final PlaceProvider placeProvider;
	private final Clock clock;

	public AdminSummary summarize(int days) {
		Instant since = Instant.now(clock).minus(Duration.ofDays(days));
		List<UsageEvent> all = events.findByOccurredAtAfterOrderByOccurredAtAsc(since);
		Map<UsageEventType, List<UsageEvent>> byType = all.stream()
				.collect(Collectors.groupingBy(UsageEvent::type));

		List<UsageEvent> shown = byType.getOrDefault(UsageEventType.PLACE_OFF_SHOWN, List.of());
		List<UsageEvent> opened = byType.getOrDefault(UsageEventType.PLACE_OFF_OPENED, List.of());
		List<UsageEvent> accepted = byType.getOrDefault(UsageEventType.PLACE_OFF_ACCEPTED, List.of());

		// TIME OFF 종류에는 두 가지가 함께 산다 — 통째 이동(source 없음)과 기간 안 재배치(MOVE·SWAP)
		List<UsageEvent> timeOpened = byType.getOrDefault(UsageEventType.TIME_OFF_OPENED, List.of());
		List<UsageEvent> timeAccepted = byType.getOrDefault(UsageEventType.TIME_OFF_ACCEPTED, List.of());

		// 수락 → 그 카드의 노출 기록. 같은 추천 id에 같은 장소가 두 번 뜰 일은 없다
		Map<String, UsageEvent> shownByKey = shown.stream()
				.collect(Collectors.toMap(e -> e.recommendationId() + "|" + e.placeId(), Function.identity(),
						(a, b) -> a));
		List<UsageEvent> acceptedCards = accepted.stream()
				.map(a -> shownByKey.get(a.recommendationId() + "|" + a.placeId()))
				.filter(card -> card != null)
				.toList();

		return new AdminSummary(
				new Period(days, since, all.size()),
				daily(all, days),
				distribution(shown, acceptedCards),
				placeOff(opened, shown, accepted, acceptedCards),
				timeOff(wholeTrip(timeOpened), wholeTrip(timeAccepted)),
				reschedule(timeOpened.stream().filter(UsageEvent::isReschedule).toList(),
						timeAccepted.stream().filter(UsageEvent::isReschedule).toList()),
				diagnosis(byType.getOrDefault(UsageEventType.DIAGNOSED, List.of())),
				usage(byType.getOrDefault(UsageEventType.CHAT_ASKED, List.of())));
	}

	/**
	 * 날짜별 기록 수. <b>기간의 모든 날을 빠짐없이 세운다</b> — 기록이 없는 날을 건너뛰면
	 * 막대가 붙어 서서 "매일 쓰였다"로 읽힌다. 날짜는 서버 시계(서울)로 가른다.
	 */
	private List<DailyCount> daily(List<UsageEvent> all, int days) {
		ZoneId zone = clock.getZone();
		LocalDate today = LocalDate.now(clock);
		// 재배치는 TIME OFF 종류를 빌려 쓰므로 세기 전에 갈라 둔다
		Map<LocalDate, Map<UsageEventType, Long>> byDate = all.stream()
				.filter(e -> !e.isReschedule())
				.collect(Collectors.groupingBy(e -> e.occurredAt().atZone(zone).toLocalDate(),
						Collectors.groupingBy(UsageEvent::type, Collectors.counting())));
		Map<LocalDate, Long> rescheduleAcceptedByDate = all.stream()
				.filter(e -> e.isReschedule() && e.type() == UsageEventType.TIME_OFF_ACCEPTED)
				.collect(Collectors.groupingBy(e -> e.occurredAt().atZone(zone).toLocalDate(), Collectors.counting()));

		List<DailyCount> result = new ArrayList<>();
		for (LocalDate date = today.minusDays(days - 1L); !date.isAfter(today); date = date.plusDays(1)) {
			Map<UsageEventType, Long> counts = byDate.getOrDefault(date, Map.of());
			result.add(new DailyCount(date,
					counts.getOrDefault(UsageEventType.DIAGNOSED, 0L),
					counts.getOrDefault(UsageEventType.PLACE_OFF_SHOWN, 0L),
					counts.getOrDefault(UsageEventType.PLACE_OFF_ACCEPTED, 0L),
					counts.getOrDefault(UsageEventType.TIME_OFF_ACCEPTED, 0L),
					rescheduleAcceptedByDate.getOrDefault(date, 0L)));
		}
		return result;
	}

	private Distribution distribution(List<UsageEvent> shown, List<UsageEvent> acceptedCards) {
		Map<String, Long> countByPlace = shown.stream()
				.collect(Collectors.groupingBy(UsageEvent::placeId, Collectors.counting()));
		long total = shown.size();

		Double hhi = hhiOf(countByPlace, total);
		Double topShare = topShareOf(countByPlace, total);

		long discoveryShown = shown.stream().filter(e -> "DISCOVERY".equals(e.source())).count();
		long discoveryAccepted = acceptedCards.stream().filter(e -> "DISCOVERY".equals(e.source())).count();

		return new Distribution(
				total,
				countByPlace.size(),
				hhi,
				effectiveOf(hhi),
				topShare,
				topPlaces(countByPlace, total),
				byRegion(shown, acceptedCards),
				rate(discoveryShown, total),
				rate(discoveryAccepted, discoveryShown));
	}

	/** 지역마다 같은 자로 다시 잰다. 노출이 많은 지역부터 */
	private List<RegionDistribution> byRegion(List<UsageEvent> shown, List<UsageEvent> acceptedCards) {
		Map<String, Long> acceptedByRegion = countBy(acceptedCards, UsageEvent::region);
		Map<String, List<UsageEvent>> shownByRegion = shown.stream()
				.filter(e -> e.region() != null)
				.collect(Collectors.groupingBy(UsageEvent::region));

		return shownByRegion.entrySet().stream()
				.map(entry -> {
					Map<String, Long> countByPlace = entry.getValue().stream()
							.collect(Collectors.groupingBy(UsageEvent::placeId, Collectors.counting()));
					long total = entry.getValue().size();
					Double hhi = hhiOf(countByPlace, total);
					String topPlace = countByPlace.entrySet().stream()
							.max(Map.Entry.comparingByValue())
							.map(top -> nameOf(top.getKey()))
							.orElse(null);
					return new RegionDistribution(entry.getKey(), total, countByPlace.size(), hhi,
							effectiveOf(hhi), topShareOf(countByPlace, total), topPlace,
							acceptedByRegion.getOrDefault(entry.getKey(), 0L));
				})
				.sorted(Comparator.comparingLong(RegionDistribution::shownCards).reversed())
				.toList();
	}

	private PlaceOff placeOff(List<UsageEvent> opened, List<UsageEvent> shown, List<UsageEvent> accepted,
			List<UsageEvent> acceptedCards) {
		Map<String, Long> statusCounts = countBy(opened, UsageEvent::status);
		long recommended = statusCounts.getOrDefault(STATUS_RECOMMENDED, 0L);

		Map<String, Long> originCounts = acceptedCards.stream()
				.collect(Collectors.groupingBy(UsageEvent::originPlaceId, Collectors.counting()));

		return new PlaceOff(
				opened.size(),
				statusCounts,
				recommended,
				accepted.size(),
				rate(accepted.size(), recommended),
				buckets(shown, acceptedCards, UsageEvent::source),
				buckets(shown, acceptedCards, e -> String.valueOf(e.position())),
				topPlaces(originCounts, acceptedCards.size()));
	}

	private TimeOff timeOff(List<UsageEvent> opened, List<UsageEvent> accepted) {
		Map<String, Long> statusCounts = countBy(opened, UsageEvent::status);
		long recommended = statusCounts.getOrDefault(STATUS_RECOMMENDED, 0L);

		Double avgShift = average(accepted.stream()
				.filter(e -> e.dayShift() != null)
				.mapToDouble(e -> Math.abs(e.dayShift())));
		Double avgImprovement = average(opened.stream()
				.filter(e -> STATUS_RECOMMENDED.equals(e.status()) && e.improvement() != null)
				.mapToDouble(UsageEvent::improvement));

		return new TimeOff(opened.size(), statusCounts, recommended, accepted.size(),
				rate(accepted.size(), recommended), avgShift, avgImprovement);
	}

	private static List<UsageEvent> wholeTrip(List<UsageEvent> rows) {
		return rows.stream().filter(e -> !e.isReschedule()).toList();
	}

	private Reschedule reschedule(List<UsageEvent> shown, List<UsageEvent> accepted) {
		long answers = shown.stream().map(UsageEvent::recommendationId).distinct().count();
		Double avgGain = average(shown.stream()
				.filter(e -> e.improvement() != null)
				.mapToDouble(UsageEvent::improvement));

		// 수락 기록에는 지역이 없다. 같은 답 · 장소 · 종류의 노출 줄에서 찾는다
		Map<String, UsageEvent> shownByKey = shown.stream()
				.collect(Collectors.toMap(AdminSummaryService::ticketKey, Function.identity(), (a, b) -> a));
		List<UsageEvent> acceptedTickets = accepted.stream()
				.map(a -> shownByKey.get(ticketKey(a)))
				.filter(ticket -> ticket != null)
				.toList();

		return new Reschedule(answers, shown.size(), acceptedTickets.size(),
				rate(acceptedTickets.size(), shown.size()),
				buckets(shown, acceptedTickets, UsageEvent::source), avgGain,
				buckets(shown, acceptedTickets, UsageEvent::region));
	}

	private static String ticketKey(UsageEvent e) {
		return e.recommendationId() + "|" + e.placeId() + "|" + e.source();
	}

	private Diagnosis diagnosis(List<UsageEvent> diagnosed) {
		long slots = sum(diagnosed, UsageEvent::slotCount);
		long scored = sum(diagnosed, UsageEvent::diagnosedCount);
		long notForecasted = sum(diagnosed, UsageEvent::notForecasted);
		long outOfDate = sum(diagnosed, UsageEvent::outOfDate);
		long notTargeted = sum(diagnosed, UsageEvent::notTargeted);

		Map<String, List<UsageEvent>> byRegion = diagnosed.stream()
				.filter(e -> e.region() != null)
				.collect(Collectors.groupingBy(UsageEvent::region, TreeMap::new, Collectors.toList()));
		List<RegionCoverage> regions = byRegion.entrySet().stream()
				.map(entry -> {
					long regionSlots = sum(entry.getValue(), UsageEvent::slotCount);
					long regionScored = sum(entry.getValue(), UsageEvent::diagnosedCount);
					long regionNotTargeted = sum(entry.getValue(), UsageEvent::notTargeted);
					return new RegionCoverage(entry.getKey(), entry.getValue().size(), regionSlots, regionScored,
							rate(regionScored, regionSlots - regionNotTargeted));
				})
				.sorted(Comparator.comparingLong(RegionCoverage::count).reversed())
				.toList();

		return new Diagnosis(diagnosed.size(), slots, scored, rate(scored, slots - notTargeted),
				notForecasted, outOfDate, notTargeted, regions);
	}

	private Usage usage(List<UsageEvent> chat) {
		return new Usage(
				courses.count(),
				courses.countByPublicCourseTrueAndTotalQuietnessNotNull(),
				chat.size(),
				countBy(chat, UsageEvent::status));
	}

	// ─── 도우미 ───────────────────────────────────────────────────────────

	/** 갈래별 노출·수락. 노출에 있는 갈래만 세운다 */
	private static List<Bucket> buckets(List<UsageEvent> shown, List<UsageEvent> acceptedCards,
			Function<UsageEvent, String> key) {
		Map<String, Long> shownBy = countBy(shown, key);
		Map<String, Long> acceptedBy = countBy(acceptedCards, key);
		List<Bucket> result = new ArrayList<>();
		for (Map.Entry<String, Long> entry : shownBy.entrySet()) {
			long acceptedCount = acceptedBy.getOrDefault(entry.getKey(), 0L);
			result.add(new Bucket(entry.getKey(), entry.getValue(), acceptedCount,
					rate(acceptedCount, entry.getValue())));
		}
		return result;
	}

	/** 상위 N곳. 이름은 받아 둔 카탈로그에서 찾고, 없으면 id 그대로 — 여기서 공사를 새로 부르지 않는다 */
	private List<PlaceCount> topPlaces(Map<String, Long> counts, long total) {
		return counts.entrySet().stream()
				.sorted(Map.Entry.<String, Long>comparingByValue().reversed())
				.limit(TOP_PLACES)
				.map(entry -> new PlaceCount(entry.getKey(), nameOf(entry.getKey()), entry.getValue(),
						total == 0 ? 0 : (double) entry.getValue() / total))
				.toList();
	}

	/** 장소 이름. 관리자 몇 명이 가끔 여는 화면이라 상한 없이 둔다 — 크기는 지역 카탈로그 합을 넘지 못한다 */
	private final Map<String, String> nameCache = new ConcurrentHashMap<>();

	private String nameOf(String placeId) {
		return nameCache.computeIfAbsent(placeId, id -> {
			try {
				return placeProvider.regionOf(id)
						.flatMap(region -> placeProvider.findInRegion(region.toRegion(), id))
						.map(Place::name)
						.orElse(id);
			}
			catch (RuntimeException e) {
				return id;
			}
		});
	}

	private static Map<String, Long> countBy(List<UsageEvent> rows, Function<UsageEvent, String> key) {
		return rows.stream()
				.map(key)
				.filter(value -> value != null && !"null".equals(value))
				.collect(Collectors.groupingBy(Function.identity(), LinkedHashMap::new, Collectors.counting()));
	}

	private static long sum(List<UsageEvent> rows, Function<UsageEvent, Integer> field) {
		return rows.stream().map(field).filter(value -> value != null).mapToLong(Integer::longValue).sum();
	}

	/** 허핀달 지수 Σ(비율²). 노출이 없으면 null */
	private static Double hhiOf(Map<String, Long> countByPlace, long total) {
		return total == 0 ? null : countByPlace.values().stream()
				.mapToDouble(count -> Math.pow((double) count / total, 2))
				.sum();
	}

	private static Double topShareOf(Map<String, Long> countByPlace, long total) {
		return total == 0 ? null : countByPlace.values().stream()
				.mapToDouble(count -> (double) count / total)
				.max().orElse(0);
	}

	/** 유효 장소 수 1/HHI. HHI가 없으면 이것도 없다 */
	private static Double effectiveOf(Double hhi) {
		return hhi == null || hhi == 0 ? null : 1 / hhi;
	}

	private static Double rate(long numerator, long denominator) {
		return denominator <= 0 ? null : (double) numerator / denominator;
	}

	private static Double average(java.util.stream.DoubleStream values) {
		var stats = values.summaryStatistics();
		return stats.getCount() == 0 ? null : stats.getAverage();
	}
}
