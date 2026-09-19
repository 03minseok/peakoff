package com.peakoff.auth.dto;

import java.time.Instant;

import com.peakoff.member.domain.Member;

/**
 * 화면에 보여줄 회원 정보.
 *
 * <p>엔티티를 그대로 내보내지 않는다. {@code Member}에는 비밀번호 해시가 들어 있어
 * 직렬화 대상이 되는 순간 응답에 섞여 나갈 수 있다. 나갈 값을 여기에 <b>명시적으로 적어두면</b>
 * 엔티티에 필드가 늘어도 응답은 그대로다.
 *
 * <p>이메일을 담는 이유: 설정 화면에서 "어느 계정으로 로그인했는지" 보여줘야 한다.
 * 토큰 안에는 넣지 않았지만(누구나 열어볼 수 있으므로) 인증된 응답 본문에는 담아도 된다.
 *
 * @param admin 관리자 페이지를 볼 수 있는가. 화면이 네비의 "관리" 링크를 이 값으로 가린다(2026-09-16).
 *              <b>화면의 편의일 뿐 권한이 아니다</b> — 실제 검사는 {@code AdminAccess}가 요청마다 한다
 * @param hasPassword 비밀번호로 로그인할 수 있는 계정인가(2026-09-20). 소셜로만 가입했으면 {@code false}.
 *              화면이 탈퇴 확인 수단을 이것으로 가른다 — 비밀번호가 없는 계정에 비밀번호를 물으면
 *              그 회원은 탈퇴할 방법이 없다. 해시가 아니라 <b>있는지 없는지</b>만 나간다
 */
public record MemberResponse(
		Long id,
		String email,
		String nickname,
		Instant createdAt,
		Instant termsAgreedAt,
		boolean admin,
		boolean hasPassword) {

	public static MemberResponse from(Member member, boolean admin) {
		return new MemberResponse(
				member.id(),
				member.email(),
				member.nickname(),
				member.createdAt(),
				member.termsAgreedAt(),
				admin,
				member.hasPassword());
	}
}
