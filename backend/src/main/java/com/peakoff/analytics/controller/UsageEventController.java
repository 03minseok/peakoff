package com.peakoff.analytics.controller;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;

import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.peakoff.analytics.dto.UsageEventRequest;
import com.peakoff.analytics.service.UsageRecorder;
import com.peakoff.global.response.ApiResponse;

/**
 * 화면이 수락 기록을 보내는 자리. <b>로그인 없이</b> 받는다 — 게스트도 PLACE OFF를 쓰기 때문이다.
 *
 * <p>무엇을 보내든 200이다. 짝이 없는 추천 id나 노출 종류는 서버가 조용히 버린다
 * ({@code UsageRecorder.accepted}). 거절을 알려주면 진짜 id를 맞춰 볼 수 있는 통로가 된다.
 */
@Tag(name = "사용 기록", description = "추천을 받아들였다는 익명 기록")
@RestController
@RequestMapping("/api/events")
@RequiredArgsConstructor
public class UsageEventController {

	private final UsageRecorder recorder;

	@Operation(summary = "추천 수락 기록", description = """
			PLACE OFF 카드로 자리를 바꿨거나 TIME OFF로 날짜를 옮겼을 때 화면이 보낸다.
			추천 응답에 실려 온 recommendationId를 그대로 돌려보낸다. 익명이며 회원 정보는 남지 않는다.""")
	@PostMapping
	public ApiResponse<Void> record(@Valid @RequestBody UsageEventRequest request) {
		recorder.accepted(request);
		return ApiResponse.ok(null);
	}
}
