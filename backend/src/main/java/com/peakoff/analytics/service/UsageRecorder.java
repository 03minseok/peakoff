package com.peakoff.analytics.service;

import java.time.Clock;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

import lombok.RequiredArgsConstructor;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import com.peakoff.analytics.domain.UsageEvent;
import com.peakoff.analytics.domain.UsageEventRepository;
import com.peakoff.analytics.domain.UsageEventType;
import com.peakoff.analytics.dto.UsageEventRequest;
import com.peakoff.chat.dto.ChatStatus;
import com.peakoff.congestion.dto.DateAlternativeResponse;
import com.peakoff.course.domain.Course;
import com.peakoff.course.domain.CourseSlot;
import com.peakoff.course.dto.SlotRescheduleResponse;
import com.peakoff.place.domain.Place;
import com.peakoff.recommendation.domain.Alternative;
import com.peakoff.recommendation.domain.Alternatives;

/**
 * 사용 기록을 남긴다. 관리자 페이지의 재료다(2026-09-16).
 *
 * <h2>⚠️ 본 기능을 절대 막지 않는다</h2>
 * 모든 메서드가 예외를 삼키고 WARN만 남긴다. 기록 한 줄 때문에 진단이나 추천이 500으로
 * 죽으면 주객이 바뀐 것이다 — 통계는 곁들이는 것이고, 빠진 한 줄은 비율을 아주 조금 흔들 뿐이다.
 *
 * <h2>노출은 서버가, 수락은 화면이</h2>
 * 답이 여기서 만들어지므로 "무엇이 떴는가"는 서버가 가장 정확히 안다. "무엇을 골랐는가"는
 * 화면만 안다. 둘을 {@code recommendationId}로 잇는다 — 서버가 답마다 새로 만들어 응답에 싣고,
 * 화면이 수락할 때 돌려보낸다. 짝이 없는 수락은 버린다({@link #accepted}).
 */
@Service
@RequiredArgsConstructor
public class UsageRecorder {

	private static final Logger log = LoggerFactory.getLogger(UsageRecorder.class);

	/** 발견 카드의 출처 이름. {@code CandidateSource}에는 없는 값이라 여기서 정한다 */
	static final String DISCOVERY_SOURCE = "DISCOVERY";

	private final UsageEventRepository repository;
	private final Clock clock;

	public void diagnosed(String region, Course course) {
		guard(() -> {
			int notForecasted = 0, outOfDate = 0, notTargeted = 0;
			for (CourseSlot slot : course.slots()) {
				if (slot.isDiagnosed()) {
					continue;
				}
				switch (slot.gap()) {
					case PLACE_NOT_FORECASTED -> notForecasted++;
					case DATE_OUT_OF_FORECAST -> outOfDate++;
					case CATEGORY_NOT_FORECASTED -> notTargeted++;
				}
			}
			repository.save(UsageEvent.diagnosed(now(), region, course.slots().size(),
					course.diagnosedCount(), notForecasted, outOfDate, notTargeted));
		});
	}

	/**
	 * PLACE OFF 답 하나. 상태 한 줄 + 카드마다 한 줄.
	 *
	 * @return 응답에 실어 보낼 추천 id. 기록에 실패해도 id는 돌려준다 — 화면이 나중에 보내는
	 *         수락은 짝이 없어 버려질 뿐, 응답 모양은 같아야 한다
	 */
	public String placeOffShown(String region, Place origin, Alternatives alternatives) {
		String recommendationId = newId();
		guard(() -> {
			Instant now = now();
			List<UsageEvent> rows = new ArrayList<>();
			rows.add(UsageEvent.placeOffOpened(now, region, recommendationId,
					alternatives.status().name(), origin.id()));

			Integer originQuietness = alternatives.originQuietness();
			List<Alternative> picked = alternatives.picked();
			for (int i = 0; i < picked.size(); i++) {
				Alternative card = picked.get(i);
				Integer improvement = originQuietness == null ? null : card.quietness() - originQuietness;
				rows.add(UsageEvent.placeOffShown(now, region, recommendationId, origin.id(),
						card.place().id(), i + 1, card.source().name(), improvement));
			}
			if (alternatives.discovery() != null) {
				// 발견 카드는 마지막 자리. 개선폭은 잴 값이 없어 비운다
				rows.add(UsageEvent.placeOffShown(now, region, recommendationId, origin.id(),
						alternatives.discovery().place().id(), picked.size() + 1, DISCOVERY_SOURCE, null));
			}
			repository.saveAll(rows);
		});
		return recommendationId;
	}

	/** TIME OFF 답 하나. 최선 날짜가 기준일에서 며칠 떨어졌는지도 남긴다 */
	public String timeOffShown(DateAlternativeResponse response) {
		String recommendationId = newId();
		guard(() -> {
			Integer bestShift = response.bestDate() == null
					? null
					: (int) ChronoUnit.DAYS.between(response.selectedDate(), response.bestDate());
			repository.save(UsageEvent.timeOffOpened(now(), recommendationId,
					response.status().name(), response.bestImprovement(), bestShift));
		});
		return recommendationId;
	}

	/**
	 * 기간 안 날짜 재배치 답 하나. 티켓(옮기기 · 맞바꾸기)마다 한 줄.
	 *
	 * <p>이 제안은 사용자가 여는 것이 아니라 <b>진단 화면이 뜰 때마다 저절로 받아 온다.</b>
	 * 그래서 "뜬 티켓 수"는 PLACE OFF의 시트 열림보다 훨씬 헤프게 쌓이고, 수락률도 그만큼 낮게 나온다 —
	 * 두 수락률을 나란히 견주지 않는다.
	 */
	public String rescheduleShown(String region, SlotRescheduleResponse response) {
		String recommendationId = newId();
		guard(() -> {
			Instant now = now();
			List<UsageEvent> rows = new ArrayList<>();
			for (SlotRescheduleResponse.Suggestion s : response.suggestions()) {
				if (s.move() != null) {
					rows.add(UsageEvent.rescheduleShown(now, region, recommendationId, s.placeId(),
							UsageEvent.RESCHEDULE_MOVE, s.move().gain(), s.move().toDay() - s.day()));
				}
				if (s.swap() != null) {
					rows.add(UsageEvent.rescheduleShown(now, region, recommendationId, s.placeId(),
							UsageEvent.RESCHEDULE_SWAP, s.swap().netGain(), s.swap().toDay() - s.day()));
				}
			}
			repository.saveAll(rows);
		});
		return recommendationId;
	}

	public void chatAsked(ChatStatus status) {
		guard(() -> repository.save(UsageEvent.chatAsked(now(), status.name())));
	}

	/**
	 * 화면이 보내 온 수락.
	 *
	 * <p>열린 엔드포인트라 <b>실제로 나간 추천을 가리킬 때만</b> 남긴다. 지어낸 id는 조용히 버린다 —
	 * 오류로 답하면 어떤 id가 진짜인지 맞춰 볼 수 있는 통로가 된다.
	 * 종류가 수락이 아니면(노출을 화면이 보내려 하면) 그것도 버린다.
	 */
	public void accepted(UsageEventRequest request) {
		guard(() -> {
			UsageEventType type = request.type();
			if (!type.reportableByClient()) {
				return;
			}
			if (type == UsageEventType.TIME_OFF_ACCEPTED && request.source() != null) {
				// 재배치 수락. 그 답에 그 장소의 그 티켓이 실려 나갔을 때만 남긴다
				if (repository.existsByRecommendationIdAndTypeAndPlaceIdAndSource(request.recommendationId(),
						UsageEventType.TIME_OFF_OPENED, request.placeId(), request.source())) {
					repository.save(UsageEvent.rescheduleAccepted(now(), request.recommendationId(),
							request.placeId(), request.source()));
				}
				return;
			}
			UsageEventType opened = type == UsageEventType.PLACE_OFF_ACCEPTED
					? UsageEventType.PLACE_OFF_OPENED
					: UsageEventType.TIME_OFF_OPENED;
			if (!repository.existsByRecommendationIdAndTypeIn(request.recommendationId(), List.of(opened))) {
				return;
			}
			UsageEvent event = type == UsageEventType.PLACE_OFF_ACCEPTED
					? UsageEvent.placeOffAccepted(now(), request.recommendationId(), request.placeId(),
							request.position())
					: UsageEvent.timeOffAccepted(now(), request.recommendationId(), request.dayShift());
			repository.save(event);
		});
	}

	private Instant now() {
		return Instant.now(clock);
	}

	private static String newId() {
		return UUID.randomUUID().toString();
	}

	private static void guard(Runnable work) {
		try {
			work.run();
		}
		catch (RuntimeException e) {
			log.warn("사용 기록을 남기지 못했습니다: {}", e.getMessage());
		}
	}
}
