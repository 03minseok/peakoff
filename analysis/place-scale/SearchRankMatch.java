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
 * 검색순위 이름을 지역 카탈로그에 <b>서비스의 PlaceNameMatcher 그대로</b> 잇는다 — search_rank.py · search_rank_abd.py가 부른다.
 *
 * 방향은 서비스가 이름만 있는 공사 목록(연관·중심 관광지)을 장소에 잇는 방향과 같다
 * ({@code KtoRecommendationProvider.NameIndex.resolve}): 상대 이름 → 카탈로그 이름 전체 중 하나.
 * 좌표가 없는 목록이라 plausible 거름망은 쓰지 않는다 (서비스도 그 경로에서 쓰지 않는다).
 *
 * 입력  args[0] catalog.tsv (id \t name)   args[1] rank.tsv (row \t name)
 * 출력  args[2] forward.tsv  row \t 이어진 카탈로그 이름(없으면 빈칸) \t 한 개씩 견줬을 때 걸리는 카탈로그 이름들(|)
 *       args[3] reverse.tsv  id \t 이어진 검색순위 이름(없으면 빈칸) \t 한 개씩 견줬을 때 걸리는 검색순위 이름들(|)
 * 지역  args[4] 법정동 코드 · args[5] 관광정보 법정동 코드 · args[6] 지역 이름 — 생략하면 서귀포
 *
 * "한 개씩 견주기"는 매처가 후보가 여럿이라 확정을 보류했는지(모호)와 닮은 이름이 아예 없는지를 가르려는 것이다.
 *
 * ⚠️ 검증용이다. 서비스 코드를 바꾸지 않고 컴파일된 클래스를 읽기만 한다.
 */
public class SearchRankMatch {

	public static void main(String[] args) throws IOException {
		PlaceNameMatcher matcher = new PlaceNameMatcher();
		Region region = args.length >= 7
				? new Region(args[4], args[5], args[6])
				: new Region("5013000000", "5013000000", "제주특별자치도 서귀포시");   // SupportedRegion.SEOGWIPO

		List<String[]> catalog = read(args[0]);
		List<String[]> ranks = read(args[1]);
		Set<String> catalogNames = new LinkedHashSet<>();
		catalog.forEach(row -> catalogNames.add(row[1]));
		Set<String> rankNames = new LinkedHashSet<>();
		ranks.forEach(row -> rankNames.add(row[1]));

		List<String> forward = new ArrayList<>();
		for (String[] row : ranks) {
			String hit = matcher.match(row[1], region, catalogNames).orElse("");
			forward.add(row[0] + "\t" + hit + "\t" + singles(matcher, region, row[1], catalogNames));
		}
		List<String> reverse = new ArrayList<>();
		for (String[] row : catalog) {
			String hit = matcher.match(row[1], region, rankNames).orElse("");
			reverse.add(row[0] + "\t" + hit + "\t" + singles(matcher, region, row[1], rankNames));
		}
		Files.write(Path.of(args[2]), forward, StandardCharsets.UTF_8);
		Files.write(Path.of(args[3]), reverse, StandardCharsets.UTF_8);
	}

	private static String singles(PlaceNameMatcher matcher, Region region, String name, Set<String> others) {
		List<String> hits = new ArrayList<>();
		for (String other : others) {
			if (matcher.match(name, region, Set.of(other)).isPresent()) {
				hits.add(other);
			}
		}
		return String.join("|", hits);
	}

	private static List<String[]> read(String path) throws IOException {
		return Files.readAllLines(Path.of(path), StandardCharsets.UTF_8).stream()
				.filter(line -> !line.isBlank())
				.map(line -> line.split("\t", -1))
				.toList();
	}
}
