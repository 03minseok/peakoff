package com.peakoff.analytics.admin;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.Parameter;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;

import lombok.RequiredArgsConstructor;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.peakoff.auth.jwt.AuthenticatedMember;
import com.peakoff.global.response.ApiResponse;

/**
 * 관리자 페이지. <b>로그인 + 허용목록</b> 둘 다 지나야 한다.
 *
 * <p>로그인은 {@code SecurityConfig}가 막고(허용 목록에 없으므로 {@code anyRequest().authenticated()}),
 * 허용목록은 {@link AdminAccess}가 메서드 첫 줄에서 본다. 아니면 404 — 이 경로가 있다는 것도
 * 알려주지 않는다.
 */
@Tag(name = "관리자", description = "사용 통계 (허용목록 계정만)")
@RestController
@RequestMapping("/api/admin")
@RequiredArgsConstructor
public class AdminController {

	static final int DEFAULT_DAYS = 30;

	private final AdminAccess adminAccess;
	private final AdminSummaryService summaryService;

	@Operation(summary = "사용 통계 요약", description = """
			최근 N일 사용 기록을 세어 한 화면 분량으로 돌려준다 — 추천 분산·PLACE OFF/TIME OFF 전환·
			진단 커버리지·사용량. 감시용이지 추천을 조정하는 도구가 아니다.""")
	@GetMapping("/summary")
	public ApiResponse<AdminSummary> summary(
			@AuthenticationPrincipal AuthenticatedMember member,
			@Parameter(description = "며칠치를 볼지 (1~365)")
			@RequestParam(defaultValue = "" + DEFAULT_DAYS)
			@Min(value = 1, message = "기간은 1일 이상이어야 합니다.")
			@Max(value = 365, message = "기간은 365일까지입니다.")
			int days) {
		adminAccess.require(member == null ? null : member.id());
		return ApiResponse.ok(summaryService.summarize(days));
	}
}
