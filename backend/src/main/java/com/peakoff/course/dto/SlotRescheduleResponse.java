package com.peakoff.course.dto;

import java.time.LocalDate;
import java.time.format.TextStyle;
import java.util.List;
import java.util.Locale;

import com.peakoff.course.domain.SlotReschedule;
import com.peakoff.course.domain.SlotRescheduleStandard;

/**
 * 여행 기간 안에서 장소 하나를 다른 날로 옮기는 제안. 진단된 칸 중 제안이 하나라도 있는 칸만 싣는다.
 *
 * <p><b>문장은 서버가 만든다</b>(CLAUDE.md 6.2) — 판단의 근거와 그것을 설명하는 말이 갈라지면 한쪽만 바뀐다.
 * 화면은 문장을 그대로 띄우고 버튼 이름("N일차로 옮기기")만 붙인다.
 *
 * <p>⚠️ 문장에 "지금 붐빈다"·"사람이 적다"를 쓰지 않는다. 같은 장소의 두 날짜를 견준 한적도 차이만 말한다.
 *
 * @param minGainLeavingWeekend 토·일에서 평일로 옮길 때의 최소 개선폭. 화면에 숫자로 박지 않고 여기서 받는다
 * @param minGainOtherwise      그 밖의 방향
 */
public record SlotRescheduleResponse(
		List<Suggestion> suggestions,
		int minGainLeavingWeekend,
		int minGainOtherwise,
		String recommendationId) {

	/** 이 답의 id를 실어 돌려준다. 화면이 티켓을 누르면 {@code POST /api/events}에 그대로 돌려보낸다 */
	public SlotRescheduleResponse withRecommendationId(String id) {
		return new SlotRescheduleResponse(suggestions, minGainLeavingWeekend, minGainOtherwise, id);
	}

	/**
	 * @param day       카드가 붙는 칸의 일차
	 * @param order     그 날 안의 순서
	 * @param placeId   장소 ID
	 * @param quietness 지금 자리의 한적도
	 */
	public record Suggestion(int day, int order, String placeId, int quietness, Move move, Swap swap) {
	}

	/**
	 * @param message 예: {@code 3일차(9월 24일 목)에 가면 한적도 61 (+38)}
	 */
	public record Move(int toDay, LocalDate toDate, int quietness, int gain, int minGain, String message) {

		static Move of(SlotReschedule.Move m) {
			String message = "%d일차(%s)에 가면 한적도 %d (%s)".formatted(m.toDay(), korean(m.toDate()), m.quietness(), signed(m.gain()));
			return new Move(m.toDay(), m.toDate(), m.quietness(), m.gain(), m.minGain(), message);
		}
	}

	/**
	 * 두 칸의 변화를 다 적는다. 합만 적으면 옮기기의 숫자 옆에서 작아 보이고, 적용 뒤 두 배지로 검산할 수도 없다.
	 *
	 * @param message 예: {@code 3일차 대릉원과 자리를 바꾸면 불국사 61 (+38) · 대릉원 58 (−12)}
	 */
	public record Swap(int toDay, LocalDate toDate, int withOrder, String withPlaceId, String withPlaceName,
			int originAfter, int partnerBefore, int partnerAfter, int netGain, int minGain, String message) {

		static Swap of(SlotReschedule.Swap s, String originName, int originQuietness) {
			String message = "%d일차 %s 자리를 바꾸면 %s %d (%s) · %s %d (%s)".formatted(
					s.toDay(), withGwa(s.withPlaceName()),
					originName, s.originAfter(), signed(s.originAfter() - originQuietness),
					s.withPlaceName(), s.partnerAfter(), signed(s.partnerAfter() - s.partnerBefore()));
			return new Swap(s.toDay(), s.toDate(), s.withOrder(), s.withPlaceId(), s.withPlaceName(),
					s.originAfter(), s.partnerBefore(), s.partnerAfter(), s.netGain(), s.minGain(), message);
		}
	}

	public static SlotRescheduleResponse of(List<SlotReschedule.Suggestion> suggestions,
			java.util.function.Function<String, String> nameOf,
			java.util.function.ToIntFunction<SlotReschedule.Suggestion> quietnessOf) {
		List<Suggestion> rows = suggestions.stream()
				.map(s -> {
					String name = nameOf.apply(s.placeId());
					int quietness = quietnessOf.applyAsInt(s);
					return new Suggestion(s.day(), s.order(), s.placeId(), quietness,
							s.move().map(Move::of).orElse(null),
							s.swap().map(x -> Swap.of(x, name, quietness)).orElse(null));
				})
				.toList();
		return new SlotRescheduleResponse(rows,
				SlotRescheduleStandard.MIN_GAIN_LEAVING_WEEKEND, SlotRescheduleStandard.MIN_GAIN_OTHERWISE, null);
	}

	/**
	 * "대릉원과" / "보문호와" — 받침으로 조사를 고른다. 화면의 {@code utils/josa.ts}와 같은 규칙.
	 * 마지막 글자가 한글이 아니면(숫자·영문) "와"로 둔다 — 틀릴 수 있지만 "과(와)"처럼 둘 다 적는 것보다 낫다.
	 */
	private static String withGwa(String word) {
		String trimmed = word.trim();
		if (trimmed.isEmpty()) {
			return word;
		}
		// "경주 불국사 [유네스코 세계유산]"처럼 꼬리표가 붙은 이름은 꼬리표 앞 글자로 받침을 본다 — 읽을 때 그렇게 읽는다
		String core = trimmed.replaceAll("\\s*[\\[(][^\\])]*[\\])]\\s*$", "").trim();
		if (core.isEmpty()) {
			core = trimmed;
		}
		char last = core.charAt(core.length() - 1);
		int index = last - 0xAC00;
		boolean closed = index >= 0 && index < 11172 && index % 28 != 0;
		return trimmed + (closed ? "과" : "와");
	}

	/** "9월 24일 목". 화면의 formatKoreanDate와 같은 모양 — 두 화면이 같은 날을 다른 말로 부르지 않게. */
	private static String korean(LocalDate date) {
		return "%d월 %d일 %s".formatted(date.getMonthValue(), date.getDayOfMonth(),
				date.getDayOfWeek().getDisplayName(TextStyle.SHORT, Locale.KOREAN));
	}

	/** {@code +38} / {@code −12} / {@code 0}. 음수는 하이픈이 아니라 마이너스 기호다 — 화면 글꼴에서 하이픈은 너무 짧다. */
	private static String signed(int value) {
		return value > 0 ? "+" + value : value < 0 ? "−" + (-value) : "0";
	}
}
