package com.peakoff.external.kto.client;

import java.time.LocalDate;
import java.time.YearMonth;
import java.time.format.DateTimeFormatter;
import java.util.HashMap;
import java.util.Map;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import com.peakoff.external.kto.client.KtoVisitorClient.VisitorTable;
import com.peakoff.place.domain.SupportedRegion;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 체급을 재는 창이 <b>다 들어온 달력월</b>인지 잠근다(2026-09-16). 카드가 "8월 방문 규모"라고 말하므로
 * 합을 낸 달과 말한 달이 같아야 한다.
 */
class KtoVisitorClientTest {

	private static final DateTimeFormatter YMD = DateTimeFormatter.ofPattern("yyyyMMdd");

	/** 지역 하나에 from부터 to까지 날마다 value를 넣는다. */
	private static void fill(Map<SupportedRegion, Map<String, Double>> daily, SupportedRegion region,
			LocalDate from, LocalDate to, double value) {
		Map<String, Double> byDate = daily.computeIfAbsent(region, r -> new HashMap<>());
		for (LocalDate date = from; !date.isAfter(to); date = date.plusDays(1)) {
			byDate.put(date.format(YMD), value);
		}
	}

	@Test
	@DisplayName("가장 최근에 다 들어온 달만 더하고, 그 달을 함께 돌려준다")
	void sumsLatestCompleteMonth() {
		Map<SupportedRegion, Map<String, Double>> daily = new HashMap<>();
		// 7/1 ~ 8/15: 7월은 다 들어왔고 8월은 보름만 있다
		fill(daily, SupportedRegion.TONGYEONG, LocalDate.of(2026, 7, 1), LocalDate.of(2026, 8, 15), 10);
		fill(daily, SupportedRegion.JEJU, LocalDate.of(2026, 7, 1), LocalDate.of(2026, 8, 15), 100);

		VisitorTable table = KtoVisitorClient.aggregate(daily);

		assertThat(table.month()).isEqualTo(YearMonth.of(2026, 7));
		assertThat(table.visitors().get(SupportedRegion.TONGYEONG)).isEqualTo(31 * 10.0);
		assertThat(table.visitors().get(SupportedRegion.JEJU)).isEqualTo(31 * 100.0);
	}

	@Test
	@DisplayName("다 들어온 달이 없으면 가장 최근 달을 있는 만큼 더한다 — 빈 표보다 낫다")
	void fallsBackToPartialLatestMonth() {
		Map<SupportedRegion, Map<String, Double>> daily = new HashMap<>();
		fill(daily, SupportedRegion.TONGYEONG, LocalDate.of(2026, 8, 3), LocalDate.of(2026, 8, 12), 5);

		VisitorTable table = KtoVisitorClient.aggregate(daily);

		assertThat(table.month()).isEqualTo(YearMonth.of(2026, 8));
		assertThat(table.visitors().get(SupportedRegion.TONGYEONG)).isEqualTo(10 * 5.0);
	}

	@Test
	@DisplayName("자료가 없으면 빈 표이고 달도 없다")
	void emptyWhenNoRows() {
		VisitorTable table = KtoVisitorClient.aggregate(Map.of());

		assertThat(table.isEmpty()).isTrue();
		assertThat(table.month()).isNull();
	}
}
