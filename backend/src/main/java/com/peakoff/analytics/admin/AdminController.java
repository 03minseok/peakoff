package com.peakoff.analytics.admin;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.Parameter;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;

import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.peakoff.global.response.ApiResponse;

/**
 * 관리자 페이지. ⚠️ <b>공모전 심사 기간에는 로그인 없이 열려 있다</b> (2026-09-19, 사용자 결정).
 *
 * <p>심사위원은 URL로만 들어오는데 기능설명서가 이 화면을 설명하므로, 잠가 두면 확인할 길이 없다.
 * 읽기 전용 집계이고 기록이 익명이라 나가는 것은 횟수와 장소별 노출 수뿐이다.
 *
 * <p><b>실제 운영에서는 다시 잠근다</b> — {@code SecurityConfig.PUBLIC_API}에서
 * {@code /api/admin/summary}를 지우고, 이 메서드 첫 줄에
 * {@code adminAccess.require(member == null ? null : member.id())}를 되살린다
 * (로그인 + 허용목록, 아니면 404). {@link AdminAccess}는 그때를 위해 그대로 두었고,
 * 지금도 {@code MemberResponse.admin}을 만드는 데 쓰인다.
 */
@Tag(name = "관리자", description = "사용 통계 (심사 기간 공개 · 읽기 전용)")
@RestController
@RequestMapping("/api/admin")
@RequiredArgsConstructor
public class AdminController {

	static final int DEFAULT_DAYS = 30;

	private final AdminSummaryService summaryService;

	@Operation(summary = "사용 통계 요약", description = """
			최근 N일 사용 기록을 세어 한 화면 분량으로 돌려준다 — 추천 분산·PLACE OFF/TIME OFF 전환·
			진단 커버리지·사용량. 감시용이지 추천을 조정하는 도구가 아니다.""")
	@GetMapping("/summary")
	public ApiResponse<AdminSummary> summary(
			@Parameter(description = "며칠치를 볼지 (1~365)")
			@RequestParam(defaultValue = "" + DEFAULT_DAYS)
			@Min(value = 1, message = "기간은 1일 이상이어야 합니다.")
			@Max(value = 365, message = "기간은 365일까지입니다.")
			int days) {
		return ApiResponse.ok(summaryService.summarize(days));
	}
}
