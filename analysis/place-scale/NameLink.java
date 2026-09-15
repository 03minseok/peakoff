import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

import com.peakoff.external.kto.support.PlaceNameMatcher;
import com.peakoff.place.domain.Region;

/**
 * 이름 목록을 다른 이름 목록에 <b>서비스의 PlaceNameMatcher 그대로</b> 잇는다 — search_rank_gate.py · search_rank_abd.py가 부른다.
 *
 * 연관 관광지 경로를 재현하는 데 쓴다 (KtoRecommendationProvider.scoreCandidates):
 *   ① 기준 장소 이름 → 연관 응답의 기준 이름들   ({@code nameMatcher.match(origin.name(), region, related.originNames())})
 *   ② 연관 이름     → 카탈로그 이름들          ({@code NameIndex.resolve})
 *
 * 입력  args[0] 후보 이름 (한 줄에 하나)   args[1] 찾을 이름 (한 줄에 하나)
 * 출력  args[2] 찾을 이름 \t 이어진 후보 이름(없으면 빈칸)
 * 지역  args[3] 법정동 코드 · args[4] 관광정보 법정동 코드 · args[5] 지역 이름 — 생략하면 서귀포
 *
 * ⚠️ 검증용이다. 서비스 코드를 바꾸지 않고 컴파일된 클래스를 읽기만 한다.
 */
public class NameLink {

	public static void main(String[] args) throws IOException {
		PlaceNameMatcher matcher = new PlaceNameMatcher();
		Region region = args.length >= 6
				? new Region(args[3], args[4], args[5])
				: new Region("5013000000", "5013000000", "제주특별자치도 서귀포시");   // SupportedRegion.SEOGWIPO

		Set<String> candidates = new LinkedHashSet<>(lines(args[0]));
		List<String> out = new ArrayList<>();
		for (String query : new LinkedHashSet<>(lines(args[1]))) {
			out.add(query + "\t" + matcher.match(query, region, candidates).orElse(""));
		}
		Files.write(Path.of(args[2]), out, StandardCharsets.UTF_8);
	}

	private static List<String> lines(String path) throws IOException {
		return Files.readAllLines(Path.of(path), StandardCharsets.UTF_8).stream().filter(s -> !s.isBlank()).toList();
	}
}
