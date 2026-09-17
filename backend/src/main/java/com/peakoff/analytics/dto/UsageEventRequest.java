package com.peakoff.analytics.dto;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

import com.peakoff.analytics.domain.UsageEventType;

/**
 * 화면이 보내는 수락 기록. <b>노출은 못 보낸다</b> — 서버가 답을 만들 때 스스로 남긴다.
 *
 * @param type             {@code PLACE_OFF_ACCEPTED} 또는 {@code TIME_OFF_ACCEPTED}만 받는다
 * @param recommendationId 추천 응답에 실려 왔던 값. 서버에 없는 값이면 조용히 버린다
 * @param placeId          PLACE OFF: 고른 카드의 장소
 * @param position         PLACE OFF: 그 카드가 몇 번째였나(1부터)
 * @param dayShift         TIME OFF: 며칠 옮겼나(음수면 앞으로)
 * @param source           기간 안 재배치: 어느 티켓을 눌렀나({@code MOVE} 옮기기 · {@code SWAP} 맞바꾸기).
 *                         {@code TIME_OFF_ACCEPTED}에 이 값이 있으면 통째 이동이 아니라 재배치 수락이다
 */
public record UsageEventRequest(

		@NotNull(message = "기록 종류가 필요합니다.")
		UsageEventType type,

		@NotBlank(message = "추천 id가 필요합니다.")
		@Size(max = 40, message = "추천 id가 너무 깁니다.")
		String recommendationId,

		@Size(max = 64, message = "장소 id가 너무 깁니다.")
		String placeId,

		@Min(value = 1, message = "자리는 1 이상이어야 합니다.")
		@Max(value = 20, message = "자리는 20 이하여야 합니다.")
		Integer position,

		@Min(value = -14, message = "날짜 이동은 앞뒤 14일까지입니다.")
		@Max(value = 14, message = "날짜 이동은 앞뒤 14일까지입니다.")
		Integer dayShift,

		@Pattern(regexp = "MOVE|SWAP", message = "재배치 종류는 MOVE 또는 SWAP입니다.")
		String source) {
}
