package com.peakoff.course.domain;

import java.util.Optional;

import com.peakoff.congestion.domain.CongestionLevel;
import com.peakoff.congestion.domain.SeasonSwing;
import com.peakoff.recommendation.domain.ScaleGrade;

/**
 * 진단 화면의 장소 카드에 <b>보조 문구 한 줄</b>을 붙일지 정한다.
 *
 * <h3>무엇을 말하는 자리인가</h3>
 * 집중률은 관광지마다 자기 최성수기를 100으로 둔 상대값이라, <b>큰 곳의 한적도 70</b>과
 * <b>작은 곳의 한적도 70</b>이 같은 사람 수를 뜻하지 않는다. 성수기에 크게 붐비는 곳이라면
 * 평소에도 사람이 있을 수 있는데 화면에는 "한적"으로만 보인다.
 *
 * <p>그렇다고 <b>"실제로는 붐빈다"고 고쳐 말할 수는 없다</b> — 그날의 절대 인원 자료가 없다.
 * 대신 우리가 실제로 계산한 것({@link SeasonSwing 진폭})만 한 줄로 덧붙인다.
 * 점수·등급·배지 색은 그대로다. 한적도 79는 여전히 한적이다.
 *
 * <h3>세 조건을 모두 넘어야 붙는다 (2026-09-16, 사용자 결정)</h3>
 * <ol>
 *   <li><b>대형</b>({@link ScaleGrade#LARGE}) — 규모가 큰 곳만. 작은 곳의 진폭은 사람 수로 옮겨 말할 근거가 약하다</li>
 *   <li><b>진폭이 크다</b>({@link SeasonSwing#peaksHard()}) — 창 안 최댓값 ≥ 90 이고 월~금 중앙값 ≤ 65</li>
 *   <li><b>그날 배지가 붐빔이 아니다</b> — 붐빔 옆에 붙으면 같은 말을 두 번 하는 것이 된다.
 *       이 줄이 필요한 자리는 <b>한적해 보이는 날</b>이다. 새 경계가 아니라 이미 화면에 선 배지를 그대로 쓴다</li>
 * </ol>
 * 실측에서 ①②를 넘는 곳은 지역 10곳·장소 972곳 중 <b>73곳</b>이었다
 * ({@code analysis/concentration-curve/RESULTS.md} 보강 2·3).
 *
 * <h3>⚠️ 규모 미상 313곳(32.2%)은 애초에 대상이 아니다</h3>
 * 등급표({@code scale-grades.json})는 한국관광 데이터랩 검색순위로 만든 <b>파일 자료</b>이고,
 * 이름을 잇지 못했거나 표에 없는 장소는 {@link ScaleGrade#UNKNOWN}이다. 그 장소들은 진폭이 아무리 커도
 * 이 줄이 붙지 않는다 — <b>이 장치의 가장 큰 구멍이고, 여기서 숨기지 않는다.</b>
 * 미상을 대형처럼 다루면 자료가 없다는 이유로 없는 말을 지어내게 된다.
 *
 * <p>같은 이유로 {@code PEAKOFF_SCALE_GATE_ENABLED=false}면 모든 장소가 미상이 되어 이 줄도 함께 사라진다.
 * 파일 자료 없이도 서비스가 그대로 도는 구조를 깨지 않는다.
 */
public final class PeakSeasonNotice {

	/**
	 * 화면에 그대로 나가는 문장.
	 *
	 * <p>⚠️ <b>"지금 붐빈다"고 말하지 않는다.</b> 근거는 이 장소의 예측 진폭이지 현장 인원이 아니다.
	 * "사람이 많다"·"방문객"처럼 인원을 세는 말도 쓰지 않는다 — 우리는 사람을 센 적이 없다.
	 */
	public static final String MESSAGE = "성수기에는 크게 붐비는 곳이에요";

	private PeakSeasonNotice() {
	}

	/**
	 * 이 칸에 붙일 문구. 조건을 하나라도 못 넘으면 빈 값이다.
	 *
	 * @param grade     그 장소의 규모 등급. 미상이면 붙이지 않는다
	 * @param swing     그 장소의 진폭. 예측을 못 이었거나 월~금 값이 없으면 빈 값으로 들어온다
	 * @param quietness 그 날짜의 한적도. <b>진단된 칸에서만</b> 부른다 — 자료 없는 칸은
	 *                  이미 "예상 혼잡 정보가 없는 장소예요"가 서 있어 두 줄이 겹친다
	 */
	public static Optional<String> of(ScaleGrade grade, Optional<SeasonSwing> swing, int quietness) {
		if (grade != ScaleGrade.LARGE) {
			return Optional.empty();
		}
		if (swing.isEmpty() || !swing.get().peaksHard()) {
			return Optional.empty();
		}
		if (CongestionLevel.fromQuietness(quietness) == CongestionLevel.CROWDED) {
			return Optional.empty();
		}
		return Optional.of(MESSAGE);
	}
}
