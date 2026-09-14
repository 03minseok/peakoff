package com.peakoff.recommendation.scale;

import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.ClassPathResource;
import org.springframework.stereotype.Component;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

import com.peakoff.recommendation.domain.ScaleGrade;
import com.peakoff.recommendation.domain.ScaleGradeProvider;

/**
 * 리소스 {@code scale-grades.json}에서 규모 등급표를 읽는다.
 *
 * <h3>표에 무엇이 있고 무엇이 없나</h3>
 * <b>장소 ID → 등급(1·2·3)뿐이다.</b> 검색건수 원본은 담지 않는다 — 서비스가 "얼마나
 * 검색됐나"를 모르면 그 값이 점수에 섞일 길이 없다. 표는 서비스 밖에서 만든다
 * ({@code analysis/place-scale/build_scale_grades.py}). 지역마다 자료의 기준기간과
 * 원본 CSV 해시를 함께 적어 두어, 어느 자료로 만든 표인지 나중에 되짚을 수 있다.
 *
 * <h3>⚠️ 이 표는 공사 OpenAPI가 아니다</h3>
 * 한국관광 데이터랩에서 내려받은 <b>파일 자료</b>다. 한적도·장소·연관·중심 관광지는 전부
 * 공사 OpenAPI를 호출해 받고, 이 표는 그 위에 얹는 보조 관문에만 쓴다. 표가 없거나 꺼져
 * 있어도 추천은 그대로 돈다 — 관문만 열린다.
 *
 * <h3>롤백</h3>
 * {@code peakoff.scale-gate.enabled=false}(환경변수 {@code PEAKOFF_SCALE_GATE_ENABLED})면
 * 표를 읽지 않고 모든 장소를 미상으로 답한다. 코드를 되돌리지 않고 관문을 끈다.
 */
@Component
public class ResourceScaleGradeProvider implements ScaleGradeProvider {

	private static final Logger log = LoggerFactory.getLogger(ResourceScaleGradeProvider.class);

	static final String RESOURCE = "scale-grades.json";

	private final Map<String, ScaleGrade> grades;
	private final boolean enabled;

	/** 스프링이 쓰는 생성자. 아래 표를 직접 넣는 생성자는 시험용이라 어느 쪽인지 적어 준다. */
	@Autowired
	public ResourceScaleGradeProvider(@Value("${peakoff.scale-gate.enabled:true}") boolean enabled) {
		this(enabled ? loadFromClasspath() : Map.of(), enabled);
		if (!enabled) {
			log.info("규모 관문이 꺼져 있습니다(peakoff.scale-gate.enabled=false). 모든 장소를 미상으로 봅니다.");
		}
	}

	ResourceScaleGradeProvider(Map<String, ScaleGrade> grades, boolean enabled) {
		this.grades = Map.copyOf(grades);
		this.enabled = enabled;
	}

	@Override
	public ScaleGrade gradeOf(String placeId) {
		if (!enabled || placeId == null) {
			return ScaleGrade.UNKNOWN;
		}
		return grades.getOrDefault(placeId, ScaleGrade.UNKNOWN);
	}

	/** 등급을 아는 장소 수. 기동 로그와 테스트가 본다. */
	public int size() {
		return grades.size();
	}

	private static Map<String, ScaleGrade> loadFromClasspath() {
		ClassPathResource resource = new ClassPathResource(RESOURCE);
		if (!resource.exists()) {
			/*
			 * 표가 없으면 관문이 열린 채로 서비스가 뜬다. 예외로 기동을 막지 않는다 —
			 * 표는 보조 자료이고, 없어서 잃는 것은 관문 하나뿐이다.
			 */
			log.warn("규모 등급표({})가 없습니다. 모든 장소를 미상으로 봅니다.", RESOURCE);
			return Map.of();
		}
		try (InputStream in = resource.getInputStream()) {
			return parse(in);
		} catch (IOException e) {
			log.warn("규모 등급표({})를 읽지 못했습니다. 모든 장소를 미상으로 봅니다. {}", RESOURCE, e.getMessage());
			return Map.of();
		}
	}

	/**
	 * 표를 읽는다. 모양은 {@code build_scale_grades.py}가 정한다:
	 * {@code {"built_from_run": ..., "regions": {"seogwipo": {"period": ..., "grades": {"126435": 3, ...}}}}}
	 *
	 * <p>같은 장소 ID가 두 지역에 있을 수는 없다(콘텐츠 ID는 전국 유일). 있더라도 나중 것이 덮는다.
	 *
	 * @throws IOException              JSON이 아니거나 읽을 수 없을 때
	 * @throws IllegalArgumentException 등급 숫자가 0~3 밖일 때 — 표가 깨진 것이라 조용히 넘기지 않는다
	 */
	static Map<String, ScaleGrade> parse(InputStream in) throws IOException {
		JsonNode root = new ObjectMapper().readTree(in);
		Map<String, ScaleGrade> grades = new HashMap<>();
		List<String> summary = new ArrayList<>();

		JsonNode regions = root.path("regions");
		for (Map.Entry<String, JsonNode> region : regions.properties()) {
			JsonNode table = region.getValue().path("grades");
			int count = 0;
			for (Map.Entry<String, JsonNode> place : table.properties()) {
				grades.put(place.getKey(), ScaleGrade.of(place.getValue().asInt()));
				count++;
			}
			summary.add("%s %d곳(%s)".formatted(region.getKey(), count, region.getValue().path("period").asText("기간 미상")));
		}
		log.info("규모 등급표를 읽었습니다. 버전={} · 지역 {}곳 · 장소 {}곳 · {}",
				root.path("built_from_run").asText("?"), regions.size(), grades.size(), String.join(" · ", summary));
		return grades;
	}
}
