package com.peakoff.recommendation.domain;

/**
 * 장소의 <b>장기 규모 등급</b>. 같은 시군구 안 검색량 순위로 셋으로 가르고, 모르면 미상이다.
 *
 * <h3>왜 이 값이 필요한가</h3>
 * 공사 집중률은 <b>관광지마다 자기 최성수기를 100으로 둔 상대값</b>이다. 그래서 작은 박물관의
 * 한적도 20과 대표 관광지의 한적도 60을 그대로 견주면, 코스의 한 칸을 <b>더 큰 곳으로</b>
 * 바꾸라고 권하게 된다 — 집중률상 여유로워 보여도 실제 규모는 더 클 수 있다.
 * 이 등급은 그 역전만 막는다({@link ScaleGate}). 점수에는 넣지 않는다.
 *
 * <h3>⚠️ 미상은 소형이 아니다</h3>
 * 검색량 자료에 없거나 이름을 잇지 못한 장소는 {@link #UNKNOWN}이다. 이것을 소형으로
 * 두면 자료가 없다는 이유로 대형 후보를 막게 된다 — 서귀포 실측(2026-09-14)에서 미상에
 * 산방산(검색 27,536)·켄싱턴리조트 같은 큰 곳이 섞여 있었다. 미상이 끼면 판단을 보류한다.
 *
 * <h3>등급 규칙 (2026-09-14, analysis/place-scale/search_rank_b2.py)</h3>
 * 상위 20% = 대형 · 중간 40% = 중형 · 하위 40% = 소형. 동률은 같은 등급이라 실제 비율은
 * 조금 어긋날 수 있다. 등급표는 서비스 밖에서 만들어 리소스로 들어온다 — 서비스는
 * "얼마나 검색됐나"를 모른다. 그래야 검색량이 점수에 섞일 길이 없다.
 */
public enum ScaleGrade {

	/** 자료 없음 · 이름 연결 실패. 관문 판단을 보류한다. */
	UNKNOWN(0),
	SMALL(1),
	MEDIUM(2),
	LARGE(3);

	private final int code;

	ScaleGrade(int code) {
		this.code = code;
	}

	public int code() {
		return code;
	}

	/** 등급을 아는가. {@link #UNKNOWN}만 거짓이다. */
	public boolean isKnown() {
		return this != UNKNOWN;
	}

	/**
	 * 등급표의 숫자(0~3)를 값으로 바꾼다.
	 *
	 * @throws IllegalArgumentException 범위 밖이면. 등급표가 깨졌다는 뜻이라 조용히 미상으로
	 *                                  읽지 않는다 — 그러면 관문이 소리 없이 꺼진다
	 */
	public static ScaleGrade of(int code) {
		for (ScaleGrade grade : values()) {
			if (grade.code == code) {
				return grade;
			}
		}
		throw new IllegalArgumentException("규모 등급은 0~3이어야 합니다. 입력값: " + code);
	}
}
