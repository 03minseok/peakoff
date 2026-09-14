package com.peakoff.recommendation.scale;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.util.Map;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import com.peakoff.recommendation.domain.ScaleGrade;

class ResourceScaleGradeProviderTest {

	private static final String TABLE = """
			{
			  "built_from_run": "20260914_224706",
			  "regions": {
			    "seogwipo": {"period": "202509-202608", "grades": {"126435": 3, "2660802": 3, "128555": 2, "2740056": 1}},
			    "gyeongju": {"period": "202509-202608", "grades": {"126166": 3}}
			  }
			}
			""";

	@Test
	@DisplayName("지역별 표를 하나로 합쳐 장소 ID로 등급을 답한다")
	void parsesAllRegions() throws Exception {
		Map<String, ScaleGrade> grades = ResourceScaleGradeProvider.parse(
				new ByteArrayInputStream(TABLE.getBytes(StandardCharsets.UTF_8)));

		assertThat(grades).hasSize(5);
		assertThat(grades.get("126435")).isEqualTo(ScaleGrade.LARGE);
		assertThat(grades.get("128555")).isEqualTo(ScaleGrade.MEDIUM);
		assertThat(grades.get("2740056")).isEqualTo(ScaleGrade.SMALL);
		assertThat(grades.get("126166")).isEqualTo(ScaleGrade.LARGE);
	}

	@Test
	@DisplayName("표에 없는 장소는 미상이다 — 예외가 아니다")
	void unknownPlaceIsUnknown() {
		ResourceScaleGradeProvider provider = new ResourceScaleGradeProvider(
				Map.of("126435", ScaleGrade.LARGE), true);

		assertThat(provider.gradeOf("126435")).isEqualTo(ScaleGrade.LARGE);
		assertThat(provider.gradeOf("no-such-place")).isEqualTo(ScaleGrade.UNKNOWN);
		assertThat(provider.gradeOf(null)).isEqualTo(ScaleGrade.UNKNOWN);
	}

	/** 롤백 스위치. 표가 있어도 꺼져 있으면 관문은 열린 채여야 한다. */
	@Test
	@DisplayName("꺼져 있으면 표가 있어도 전부 미상이다")
	void disabledIgnoresTable() {
		ResourceScaleGradeProvider provider = new ResourceScaleGradeProvider(
				Map.of("126435", ScaleGrade.LARGE), false);

		assertThat(provider.gradeOf("126435")).isEqualTo(ScaleGrade.UNKNOWN);
	}

	@Test
	@DisplayName("등급 숫자가 범위 밖이면 표가 깨진 것이라 읽기를 멈춘다")
	void rejectsBrokenTable() {
		String broken = """
				{"regions": {"seogwipo": {"grades": {"126435": 9}}}}
				""";

		assertThatThrownBy(() -> ResourceScaleGradeProvider.parse(
				new ByteArrayInputStream(broken.getBytes(StandardCharsets.UTF_8))))
				.isInstanceOf(IllegalArgumentException.class);
	}

	/**
	 * 리소스에 실린 표가 실제로 읽히는가. 표의 모양이 바뀌었는데 파서가 따라가지 못하면
	 * 서버는 경고 한 줄만 남기고 관문이 소리 없이 꺼진다 — 그것을 여기서 잡는다.
	 * 성산일출봉(126435)은 서귀포 검색 2위라 표가 살아 있는 한 대형이다.
	 */
	@Test
	@DisplayName("번들된 등급표를 읽는다 — 10개 지역, 성산일출봉은 대형")
	void loadsBundledTable() {
		ResourceScaleGradeProvider provider = new ResourceScaleGradeProvider(true, true);

		assertThat(provider.size()).isGreaterThan(500);
		assertThat(provider.gradeOf("126435")).isEqualTo(ScaleGrade.LARGE);
	}

	@Test
	@DisplayName("발견 후보 목록은 등급과 따로 읽고, 스위치가 꺼지면 후보가 없다")
	void parsesDiscovery() throws Exception {
		String table = """
				{"regions": {"gapyeong": {"period": "202507-202606", "grades": {"126668": 3}, "discovery": ["2027365", "3401111"]}}}
				""";
		ResourceScaleGradeProvider.Table parsed = ResourceScaleGradeProvider.parseTable(
				new ByteArrayInputStream(table.getBytes(StandardCharsets.UTF_8)));

		assertThat(parsed.grades()).containsOnlyKeys("126668");
		assertThat(parsed.discovery()).containsExactlyInAnyOrder("2027365", "3401111");

		ResourceScaleGradeProvider on = new ResourceScaleGradeProvider(parsed, true, true);
		assertThat(on.contains("2027365")).isTrue();
		assertThat(on.contains("126668")).isFalse();
		assertThat(on.contains(null)).isFalse();

		ResourceScaleGradeProvider off = new ResourceScaleGradeProvider(parsed, true, false);
		assertThat(off.contains("2027365")).isFalse();
		assertThat(off.gradeOf("126668")).isEqualTo(ScaleGrade.LARGE);
	}

	/** 번들 표의 발견 후보. 340곳은 analysis/place-scale/RESULTS.md 10~11절의 실측값이다. */
	@Test
	@DisplayName("번들된 표에 발견 후보가 있고, 등급표와 겹치지 않는다")
	void bundledDiscovery() {
		ResourceScaleGradeProvider provider = new ResourceScaleGradeProvider(true, true);

		assertThat(provider.discoverySize()).isEqualTo(340);
		assertThat(provider.contains("126435")).isFalse();
	}

	@Test
	@DisplayName("빈 표는 빈 등급이다")
	void emptyTable() throws Exception {
		Map<String, ScaleGrade> grades = ResourceScaleGradeProvider.parse(
				new ByteArrayInputStream("{}".getBytes(StandardCharsets.UTF_8)));

		assertThat(grades).isEmpty();
	}
}
