package com.peakoff.course.domain;

import java.util.List;
import java.util.Optional;

import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;

/**
 * 저장된 코스 저장소.
 *
 * <p><b>조회 메서드가 전부 {@code memberId}를 함께 받는다.</b> 이것이 소유권 검사다.
 * {@code findById(courseId)}로 먼저 꺼낸 뒤 "내 것인가"를 확인하는 방식이면
 * 확인을 한 곳에서라도 빠뜨리는 순간 남의 코스가 열린다. 아예 남의 것은 찾아지지 않게 두면
 * 그 실수를 할 자리가 없어진다.
 *
 * <p>그래서 남의 코스를 물으면 "없음"이 되어 404가 나간다. 403으로 답하면
 * "그 코스는 있는데 네 것이 아니다"를 알려주는 셈이라, 남의 코스 존재 여부를 확인하는 통로가 된다.
 */
public interface SavedCourseRepository extends JpaRepository<SavedCourse, Long> {

	/**
	 * 내 코스 목록. 최근 저장한 것이 위로 온다.
	 *
	 * <p>{@code @EntityGraph}로 장소까지 한 번에 읽는다. 없으면 코스마다 장소를 따로 읽어
	 * 목록에 10개가 있을 때 쿼리가 11번 나간다(N+1). 화면이 장소 수를 보여주므로 어차피 필요하다.
	 */
	@EntityGraph(attributePaths = "places")
	List<SavedCourse> findByMemberIdOrderByCreatedAtDesc(Long memberId);

	@EntityGraph(attributePaths = "places")
	Optional<SavedCourse> findByIdAndMemberId(Long id, Long memberId);

	/**
	 * 최근 저장된 코스. <b>주인을 가리지 않는다</b> — 홈의 "요즘 저장된 여행"에 쓴다.
	 *
	 * <p>이 저장소의 다른 메서드가 전부 {@code memberId}를 받는 것과 어긋나 보이지만,
	 * 여기서 나가는 것은 코스 자체가 아니라 <b>익명 요약</b>이다({@code PublicCourseSummary}).
	 * 이름도 id도 담기지 않아 열어 볼 길이 없다.
	 *
	 * <p>⚠️ <b>보는 사람이 누구든 같은 목록이다</b> (2026-08-31). 한때
	 * {@code findTop12ByMemberIdNot…}으로 자기 코스를 뺐다 — 목록 이름이
	 * "다른 사람들의 여행"이었기 때문인데, 그러면 <b>저장한 사람만 자기 코스를 못 본다.</b>
	 * 홈의 빈 목록 문구가 이미 "코스를 짜고 저장하면 여기 처음으로 올라와요"라고
	 * 말하고 있었으니, 실제 동작과 어긋나 있던 쪽은 거르기였다.
	 * 이름을 바꾸고 거르기를 걷었다.
	 *
	 * <p><b>공개·진단된 것만 세어 12개다</b> (2026-09-16). 예전에는 최근 12개를 집은 뒤
	 * 서비스가 공개·진단으로 걸렀다. 그러면 비공개 저장이 12번 이어지는 순간 홈이 비고,
	 * 시연 데이터를 계정 순서로 넣었을 때 마지막 두 사람만 보였다. 조건을 조회에 넣으면
	 * 보여줄 코스가 있는 한 목록이 차 있다. {@code publicCourse = true}만 잡으므로
	 * 고른 적 없는 옛 코스(null)는 {@code isPublic()}과 같이 빠진다.
	 */
	@EntityGraph(attributePaths = "places")
	List<SavedCourse> findTop12ByPublicCourseTrueAndTotalQuietnessNotNullOrderByCreatedAtDesc();

	/** 저장 상한을 넘었는지 확인할 때 쓴다. */
	long countByMemberId(Long memberId);

	/** 관리자 통계 — 홈에 나갈 수 있는(공개·진단된) 코스 수 */
	long countByPublicCourseTrueAndTotalQuietnessNotNull();

	/**
	 * 공유 링크로 찾는다. <b>주인을 가리지 않는다</b> — 링크를 받은 사람은 누구든(게스트도) 본다.
	 *
	 * <p>{@code memberId} 없이 여는 두 번째 자리다({@code findTop12…}이 첫 번째). 여기서는 토큰이
	 * 소유권 검사 노릇을 한다 — 추측 불가한 열쇠를 들고 왔다는 것이 "주인이 준 링크"라는 증거다.
	 * 열쇠가 그 역할을 하려면 토큰이 짧거나 순차적이어서는 안 된다({@code SavedCourse.shareToken}).
	 */
	@EntityGraph(attributePaths = "places")
	Optional<SavedCourse> findByShareToken(String shareToken);

	/**
	 * 그 회원의 코스를 전부 지운다. 탈퇴할 때 쓴다.
	 *
	 * <p>파생 삭제 메서드는 <b>엔티티를 읽어 하나씩 지운다.</b> 그래서
	 * {@code SavedCourse.places}의 {@code cascade}·{@code orphanRemoval}이 그대로 걸려
	 * 담긴 장소도 함께 사라진다. {@code deleteAllInBatch} 같은 일괄 삭제로 바꾸면
	 * 그 연쇄가 건너뛰어져 장소만 남고 외래키 제약에 걸린다.
	 */
	void deleteByMemberId(Long memberId);
}
