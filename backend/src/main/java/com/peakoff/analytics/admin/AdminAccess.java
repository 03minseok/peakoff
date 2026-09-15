package com.peakoff.analytics.admin;

import java.util.Locale;
import java.util.Set;
import java.util.stream.Collectors;

import org.springframework.stereotype.Service;

import com.peakoff.global.error.NotFoundException;
import com.peakoff.member.domain.Member;
import com.peakoff.member.domain.MemberRepository;

/**
 * 누가 관리자인가. 설정의 이메일 허용목록으로 가른다(2026-09-16).
 *
 * <h2>거절은 404다</h2>
 * 403으로 답하면 "관리자 경로가 있다"를 알려주는 셈이다. 남의 코스를 404로 답하는 것과
 * 같은 방식이다({@code SavedCourseRepository} 주석) — 권한 없는 사람에게는 그 경로가 없다.
 *
 * <h2>이메일이 없는 회원</h2>
 * 카카오로만 가입하면 이메일이 없을 수 있다({@code Member.email} nullable). 그 계정은 관리자가
 * 될 수 없다 — 허용목록이 이메일이라서다. 관리자는 이메일로 가입한 계정을 쓴다.
 */
@Service
public class AdminAccess {

	private final Set<String> allowed;
	private final MemberRepository memberRepository;

	public AdminAccess(AdminProperties properties, MemberRepository memberRepository) {
		this.allowed = properties.emails().stream()
				.map(AdminAccess::normalize)
				.filter(email -> !email.isEmpty())
				.collect(Collectors.toUnmodifiableSet());
		this.memberRepository = memberRepository;
	}

	public boolean isAdmin(Member member) {
		return member != null && member.email() != null && allowed.contains(normalize(member.email()));
	}

	public boolean isAdmin(Long memberId) {
		return memberId != null && memberRepository.findById(memberId).map(this::isAdmin).orElse(false);
	}

	/** 관리자가 아니면 404. 관리자 API의 첫 줄에서 부른다 */
	public void require(Long memberId) {
		if (!isAdmin(memberId)) {
			throw new NotFoundException("페이지를 찾을 수 없습니다.");
		}
	}

	private static String normalize(String email) {
		return email == null ? "" : email.trim().toLowerCase(Locale.ROOT);
	}
}
