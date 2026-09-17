package com.peakoff.analytics.domain;

import java.time.Instant;
import java.util.Objects;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.Table;

/**
 * 사용 기록 한 줄. 관리자 페이지가 이것을 세어 통계를 만든다(2026-09-16).
 *
 * <h2>⚠️ 공사 데이터를 적재하는 것이 아니다</h2>
 * 남는 것은 <b>무엇이 떴고 무엇이 눌렸는가</b>다. 한적도·집중률 같은 공사 계산값은 담지 않는다 —
 * {@code improvement}는 두 값의 차이(파생값)이고, 그 자체로는 어느 장소의 예측도 되살릴 수 없다.
 * {@code FavoritePlace}·{@code SavedCoursePlace}가 장소 id를 남기는 것과 같은 성격이다.
 *
 * <h2>익명이다</h2>
 * 회원 id를 붙이지 않는다. 통계는 전부 건수와 비율이라 누가 눌렀는지가 필요 없고,
 * 붙이는 순간 개인 행동 추적이 된다.
 *
 * <h2>한 테이블, 빈 칸 많음</h2>
 * 종류마다 쓰는 칸이 다르다(진단은 칸 수, PLACE OFF는 장소·자리·출처). 종류별 테이블로 가르면
 * 통계 하나에 조회가 여럿이 되고, 합치면 빈 칸이 생긴다. 후자를 골랐다 — 관리자 집계는
 * 기간으로 한 번 읽어 메모리에서 센다.
 *
 * <p>⚠️ 모든 칸이 null 허용이다. {@code ddl-auto: update}는 이미 행이 있는 테이블에 not null
 * 칸을 붙이지 못한다({@code FavoritePlace} 주석). 채우는 책임은 {@code UsageRecorder}가 진다.
 */
@Entity
@Table(
		name = "usage_events",
		indexes = {
				@Index(name = "ix_usage_events_occurred", columnList = "occurred_at"),
				@Index(name = "ix_usage_events_recommendation", columnList = "recommendation_id")
		})
public class UsageEvent {

	@Id
	@GeneratedValue(strategy = GenerationType.IDENTITY)
	private Long id;

	@Enumerated(EnumType.STRING)
	@Column(nullable = false, length = 32)
	private UsageEventType type;

	@Column(name = "occurred_at", nullable = false, updatable = false)
	private Instant occurredAt;

	/** 지역 슬러그. 모르면 null(TIME OFF·챗봇) */
	@Column(length = 30)
	private String region;

	/** 노출과 수락을 잇는 열쇠. 서버가 답마다 새로 만든다 */
	@Column(name = "recommendation_id", length = 40)
	private String recommendationId;

	/** PLACE OFF 6종 · TIME OFF 5종 · 챗봇 4종의 이름 */
	@Column(length = 40)
	private String status;

	/** 카드의 장소(노출·수락) */
	@Column(name = "place_id", length = 64)
	private String placeId;

	/** 교체 대상이던 원래 장소 */
	@Column(name = "origin_place_id", length = 64)
	private String originPlaceId;

	/** 카드가 몇 번째 자리에 섰나(1부터) */
	private Integer position;

	/** RELATED · REGIONAL_FALLBACK · DISCOVERY */
	@Column(length = 24)
	private String source;

	/** 개선폭(+N). PLACE OFF는 카드와 원래 자리의 차, TIME OFF는 최선 날짜의 차 */
	private Integer improvement;

	/** 날짜를 며칠 옮겼나(음수면 앞으로) */
	@Column(name = "day_shift")
	private Integer dayShift;

	/** 진단: 코스 칸 수와 못 매긴 이유별 수 */
	@Column(name = "slot_count")
	private Integer slotCount;

	@Column(name = "diagnosed_count")
	private Integer diagnosedCount;

	@Column(name = "not_forecasted")
	private Integer notForecasted;

	@Column(name = "out_of_date")
	private Integer outOfDate;

	@Column(name = "not_targeted")
	private Integer notTargeted;

	protected UsageEvent() {
	}

	private UsageEvent(UsageEventType type, Instant occurredAt) {
		this.type = Objects.requireNonNull(type, "기록 종류는 필수입니다.");
		this.occurredAt = Objects.requireNonNull(occurredAt, "발생 시각은 필수입니다.");
	}

	public static UsageEvent diagnosed(Instant now, String region, int slotCount, int diagnosedCount,
			int notForecasted, int outOfDate, int notTargeted) {
		UsageEvent event = new UsageEvent(UsageEventType.DIAGNOSED, now);
		event.region = region;
		event.slotCount = slotCount;
		event.diagnosedCount = diagnosedCount;
		event.notForecasted = notForecasted;
		event.outOfDate = outOfDate;
		event.notTargeted = notTargeted;
		return event;
	}

	public static UsageEvent placeOffOpened(Instant now, String region, String recommendationId,
			String status, String originPlaceId) {
		UsageEvent event = new UsageEvent(UsageEventType.PLACE_OFF_OPENED, now);
		event.region = region;
		event.recommendationId = recommendationId;
		event.status = status;
		event.originPlaceId = originPlaceId;
		return event;
	}

	public static UsageEvent placeOffShown(Instant now, String region, String recommendationId,
			String originPlaceId, String placeId, int position, String source, Integer improvement) {
		UsageEvent event = new UsageEvent(UsageEventType.PLACE_OFF_SHOWN, now);
		event.region = region;
		event.recommendationId = recommendationId;
		event.originPlaceId = originPlaceId;
		event.placeId = placeId;
		event.position = position;
		event.source = source;
		event.improvement = improvement;
		return event;
	}

	public static UsageEvent placeOffAccepted(Instant now, String recommendationId, String placeId,
			Integer position) {
		UsageEvent event = new UsageEvent(UsageEventType.PLACE_OFF_ACCEPTED, now);
		event.recommendationId = recommendationId;
		event.placeId = placeId;
		event.position = position;
		return event;
	}

	public static UsageEvent timeOffOpened(Instant now, String recommendationId, String status,
			Integer bestImprovement, Integer bestDayShift) {
		UsageEvent event = new UsageEvent(UsageEventType.TIME_OFF_OPENED, now);
		event.recommendationId = recommendationId;
		event.status = status;
		event.improvement = bestImprovement;
		event.dayShift = bestDayShift;
		return event;
	}

	public static UsageEvent timeOffAccepted(Instant now, String recommendationId, Integer dayShift) {
		UsageEvent event = new UsageEvent(UsageEventType.TIME_OFF_ACCEPTED, now);
		event.recommendationId = recommendationId;
		event.dayShift = dayShift;
		return event;
	}

	/**
	 * 기간 안 날짜 재배치의 제안 티켓 한 장(옮기기 · 맞바꾸기).
	 *
	 * <h3>왜 새 종류를 만들지 않았나</h3>
	 * {@code type} 열은 테이블이 만들어질 때의 enum 값 목록에 묶인다(H2는 {@code enum(...)} 열,
	 * PostgreSQL은 {@code check (type in (...))}). {@code ddl-auto: update}는 이 제약을 고쳐 주지 않아서,
	 * 종류를 늘리면 <b>이미 떠 있는 DB에서는 저장이 실패하고 기록만 조용히 사라진다</b>(기록 실패는 삼킨다).
	 * 그래서 같은 가족인 TIME OFF 종류를 쓰고 {@code source}로 가른다 — 통째 이동은 {@code source}가
	 * 비어 있고, 재배치는 {@link #RESCHEDULE_MOVE} / {@link #RESCHEDULE_SWAP}다.
	 *
	 * @param placeId  옮기자고 권한 장소(원래 칸)
	 * @param gain     옮기기는 그 칸의 개선폭, 맞바꾸기는 두 칸 순개선
	 * @param dayShift 며칠 뒤(앞)의 일차로 가는가
	 */
	public static UsageEvent rescheduleShown(Instant now, String region, String recommendationId,
			String placeId, String kind, int gain, int dayShift) {
		UsageEvent event = new UsageEvent(UsageEventType.TIME_OFF_OPENED, now);
		event.region = region;
		event.recommendationId = recommendationId;
		event.placeId = placeId;
		event.source = kind;
		event.improvement = gain;
		event.dayShift = dayShift;
		return event;
	}

	public static UsageEvent rescheduleAccepted(Instant now, String recommendationId, String placeId,
			String kind) {
		UsageEvent event = new UsageEvent(UsageEventType.TIME_OFF_ACCEPTED, now);
		event.recommendationId = recommendationId;
		event.placeId = placeId;
		event.source = kind;
		return event;
	}

	public static final String RESCHEDULE_MOVE = "MOVE";
	public static final String RESCHEDULE_SWAP = "SWAP";

	/** 기간 안 재배치의 기록인가. 아니면 여행 날짜를 통째로 옮기는 TIME OFF다 */
	public boolean isReschedule() {
		return RESCHEDULE_MOVE.equals(source) || RESCHEDULE_SWAP.equals(source);
	}

	public static UsageEvent chatAsked(Instant now, String status) {
		UsageEvent event = new UsageEvent(UsageEventType.CHAT_ASKED, now);
		event.status = status;
		return event;
	}

	public UsageEventType type() {
		return type;
	}

	public Instant occurredAt() {
		return occurredAt;
	}

	public String region() {
		return region;
	}

	public String recommendationId() {
		return recommendationId;
	}

	public String status() {
		return status;
	}

	public String placeId() {
		return placeId;
	}

	public String originPlaceId() {
		return originPlaceId;
	}

	public Integer position() {
		return position;
	}

	public String source() {
		return source;
	}

	public Integer improvement() {
		return improvement;
	}

	public Integer dayShift() {
		return dayShift;
	}

	public Integer slotCount() {
		return slotCount;
	}

	public Integer diagnosedCount() {
		return diagnosedCount;
	}

	public Integer notForecasted() {
		return notForecasted;
	}

	public Integer outOfDate() {
		return outOfDate;
	}

	public Integer notTargeted() {
		return notTargeted;
	}
}
