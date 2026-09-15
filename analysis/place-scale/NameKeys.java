import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;

import com.peakoff.external.kto.support.PlaceNameMatcher;
import com.peakoff.place.domain.Region;

/**
 * 이름마다 <b>서비스의 정규화 결과</b>({@link PlaceNameMatcher#normalized})를 뽑는다 — search_rank_abd.py가 부른다.
 *
 * 이름 연결 감사에서 "정규화한 이름이 정확히 같은가"를 서비스와 같은 규칙으로 판정하려고 쓴다.
 * 파이썬이 정규화를 흉내 내지 않기 위한 도구다.
 *
 * 입력  args[0] 법정동 코드  args[1] 관광정보 법정동 코드  args[2] 지역 이름("제주특별자치도 서귀포시")
 *       args[3] 이름 (한 줄에 하나)
 * 출력  args[4] 이름 \t 정규화 결과
 *
 * ⚠️ 검증용이다. 서비스 코드를 바꾸지 않고 컴파일된 클래스를 읽기만 한다.
 */
public class NameKeys {

	public static void main(String[] args) throws IOException {
		PlaceNameMatcher matcher = new PlaceNameMatcher();
		Region region = new Region(args[0], args[1], args[2]);
		List<String> out = new ArrayList<>();
		for (String name : new LinkedHashSet<>(Files.readAllLines(Path.of(args[3]), StandardCharsets.UTF_8))) {
			if (!name.isBlank()) {
				out.add(name + "\t" + matcher.normalized(name, region));
			}
		}
		Files.write(Path.of(args[4]), out, StandardCharsets.UTF_8);
	}
}
