package com.peakoff.analytics.admin;

import java.util.List;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * 관리자 설정. {@code peakoff.admin} 아래 값을 받는다.
 *
 * @param emails 관리자 계정의 이메일. 환경변수 {@code PEAKOFF_ADMIN_EMAILS}에 쉼표로 여럿 적는다.
 *               비어 있으면 관리자가 없다 — 역할 칸을 DB에 두지 않고 설정으로 가른다.
 *               회원 수가 적고 관리자는 팀 둘뿐이라, 화면에서 권한을 주고 뺏는 기능은 만들지 않는다
 */
@ConfigurationProperties(prefix = "peakoff.admin")
public record AdminProperties(List<String> emails) {

	public AdminProperties {
		emails = emails == null ? List.of() : List.copyOf(emails);
	}
}
