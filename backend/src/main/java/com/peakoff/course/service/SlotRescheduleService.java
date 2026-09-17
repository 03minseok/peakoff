package com.peakoff.course.service;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import com.peakoff.analytics.service.UsageRecorder;
import com.peakoff.congestion.domain.CongestionProvider;
import com.peakoff.course.domain.SlotReschedule;
import com.peakoff.course.domain.SlotReschedule.Candidate;
import com.peakoff.course.domain.SlotReschedule.Stop;
import com.peakoff.course.dto.CourseDiagnosisRequest;
import com.peakoff.course.dto.SlotRescheduleResponse;
import com.peakoff.place.domain.Place;
import com.peakoff.place.domain.SupportedRegion;
import com.peakoff.place.service.PlaceService;

/**
 * 여행 기간 안에서 장소 하나를 다른 날로 옮기면 얼마나 나아지는지 — 칸마다 옮기기·맞바꾸기 제안을 만든다.
 *
 * <p>입력은 진단과 같은 코스다({@link CourseDiagnosisRequest}). 화면이 이미 갖고 있는 것을 다시 받으므로
 * 새 요청 모양이 없다. 판정은 {@link SlotReschedule}이 하고, 여기서는 그 판정이 볼 표 —
 * <b>칸마다 기간 안 날짜별 한적도</b>와 <b>일차별 경로(좌표)</b> — 를 받아 둔 예측·장소에서 꺼내 줄 뿐이다.
 *
 * <p>공사 호출이 늘지 않는다. 칸 수 × 여행 일수(최대 50 × 7)만큼 캐시를 읽는다.
 *
 * <p>진단 전에는 부르지 않는다 — 그 규칙은 화면이 지킨다(진단 응답이 온 뒤에만 부른다). "첫 코스는 사용자의 의도를 존중한다."
 */
@Service
@RequiredArgsConstructor
public class SlotRescheduleService {

	private final PlaceService placeService;
	private final CongestionProvider congestionProvider;
	private final UsageRecorder recorder;

	public SlotRescheduleResponse suggest(CourseDiagnosisRequest request) {
		SupportedRegion.fromSlug(request.region());   // 지원 지역인지 — 아니면 400
		int days = request.nights() + 1;
		LocalDate start = request.startDate();

		Map<Integer, List<Stop>> routeByDay = new HashMap<>();
		Map<String, String> names = new HashMap<>();
		Map<String, Integer> quietnessNow = new HashMap<>();
		List<Candidate> candidates = new ArrayList<>();

		for (CourseDiagnosisRequest.SlotRequest slot : request.slots()) {
			Place place = placeService.getById(slot.placeId());
			// 예측이 없는 칸(밥집)도 그날의 일정이라 칸 수 상한과 앞·뒤 거리에는 센다. 후보는 아니다
			routeByDay.computeIfAbsent(slot.day(), day -> new ArrayList<>()).add(new Stop(slot.order(), place));
			names.put(place.id(), place.name());
			if (!congestionProvider.hasData(place.id())) {
				continue;
			}
			Map<Integer, Integer> byDay = new HashMap<>();
			for (int day = 1; day <= days; day++) {
				LocalDate date = start.plusDays(day - 1L);
				if (congestionProvider.hasData(place.id(), date)) {       // 창 밖 날짜는 여기서 빠진다
					byDay.put(day, congestionProvider.quietnessOf(place.id(), date));
				}
			}
			if (!byDay.containsKey(slot.day())) {
				continue;                                                  // 자기 날이 창 밖이면 진단도 안 된 칸이다
			}
			candidates.add(new Candidate(slot.day(), slot.order(), place.id(), place.name(), byDay));
			quietnessNow.put(key(slot.day(), slot.order()), byDay.get(slot.day()));
		}

		List<SlotReschedule.Suggestion> suggestions = SlotReschedule.suggest(candidates, routeByDay, start, days);
		SlotRescheduleResponse response = SlotRescheduleResponse.of(suggestions, names::get,
				s -> quietnessNow.get(key(s.day(), s.order())));
		// 제안이 없으면 남길 것도 이을 것도 없다 — 관리자 통계는 "뜬 티켓"만 센다
		return suggestions.isEmpty()
				? response
				: response.withRecommendationId(recorder.rescheduleShown(request.region(), response));
	}

	private static String key(int day, int order) {
		return day + ":" + order;
	}
}
