package com.peakoff.place.domain;

import java.util.Collection;
import java.util.Comparator;
import java.util.List;

/**
 * 이름 검색과 그 결과의 순서.
 *
 * <h3>왜 순서를 매기는가</h3>
 * 예전에는 이름에 검색어가 든 장소를 <b>공사 응답 순서 그대로</b> 앞에서 잘랐다.
 * 경주에서 "불국사"를 치면 불국사한옥팜스테이 · 불국사한옥동오당 · 불국사밀면이 먼저 서고
 * 정작 "경주 불국사 [유네스코 세계유산]"은 넷째였다 — limit이 작으면 아예 잘려 나간다.
 * 코스에 담으려고 찾는 것은 대개 관광지인데 숙소와 식당이 그 앞을 막고 있었다.
 *
 * <h3>순서 (위에서부터)</h3>
 * <ol>
 *   <li><b>관광 분류가 먼저</b> — 음식점·숙박처럼 집중률 예측 대상이 아닌 분류는 뒤로 간다
 *       ({@link PlaceCategories#isForecastTarget}). 빼는 것이 아니라 미루는 것이라
 *       "불국사밀면"을 치면 여전히 그 식당이 나온다.</li>
 *   <li><b>이름이 검색어에 가까운 순</b> — 같음 → 낱말로 들어 있음 → 검색어로 시작하거나 끝남 → 포함.
 *       "낱말"은 띄어쓰기로 끊긴 토막이 검색어와 맞아떨어지는 것이다. "설악산"을 치면
 *       "설악산 울산바위"가 "설악산책"(설악 산책)보다 앞선다. 공사 이름이 지역어를 앞에 붙여도
 *       ("경주 불국사") 이 칸에서 잡힌다 — 지역어를 직접 떼지 않는 것은 이 자리가 지역을 모르기 때문이다.</li>
 *   <li><b>짧은 이름이 먼저</b> — "불국사"를 쳤을 때 "경주 불국사"가 "불국사 삼층석탑"보다 앞선다.</li>
 *   <li>그래도 같으면 이름순 — 지역 카탈로그가 순서 없는 맵({@code Map.copyOf})이라
 *       넘겨받은 순서에 기대면 서버를 다시 띄울 때마다 결과가 달라진다.</li>
 * </ol>
 *
 * <p>⚠️ <b>한적도를 보지 않는다.</b> 코스 편집 화면은 점수로 사람을 이끌지 않는다 —
 * 여기서 쓰는 것은 분류와 이름뿐이다. 예측 대상 "분류"인지만 묻고, 그 장소에 실제로
 * 자료가 있는지는 묻지 않는다.
 */
public final class PlaceSearch {

	private PlaceSearch() {
	}

	/**
	 * @param limit 최대 개수. 순서를 매긴 <b>뒤에</b> 자른다 — 먼저 자르면 본체가 잘려 나간다
	 */
	public static List<Place> search(Collection<Place> places, String keyword, int limit) {
		String needle = squeeze(keyword);
		if (needle.isEmpty()) {
			return List.of();
		}
		return places.stream()
				.filter(place -> squeeze(place.name()).contains(needle))
				.sorted(Comparator
						.comparing((Place place) -> !PlaceCategories.isForecastTarget(place.category()))
						.thenComparing(place -> Closeness.of(place.name(), needle))
						.thenComparingInt(place -> coreOf(place.name()).length())
						.thenComparing(Place::name))
				.limit(limit)
				.toList();
	}

	/** 이름이 검색어에 얼마나 가까운가. 선언 순서가 곧 우선순위다. */
	private enum Closeness {
		SAME, WORD, EDGE, INSIDE;

		static Closeness of(String name, String needle) {
			String core = coreOf(name);
			if (core.equals(needle)) {
				return SAME;
			}
			if (hasAsWords(name, needle)) {
				return WORD;
			}
			return core.startsWith(needle) || core.endsWith(needle) ? EDGE : INSIDE;
		}

		/** 이어진 토막 몇 개를 붙인 것이 검색어와 같은가. 사람이 "동궁과월지"로 붙여 쳐도 맞는다. */
		private static boolean hasAsWords(String name, String needle) {
			String[] words = withoutTags(name).trim().toLowerCase().split("\\s+");
			for (int from = 0; from < words.length; from++) {
				StringBuilder joined = new StringBuilder();
				for (int to = from; to < words.length && joined.length() < needle.length(); to++) {
					joined.append(words[to]);
					if (joined.toString().equals(needle)) {
						return true;
					}
				}
			}
			return false;
		}
	}

	/**
	 * 견줄 때 쓰는 이름의 몸통. 공사가 붙인 꼬리표("[유네스코 세계유산]", "(경주)")를 뗀다.
	 * 찾는 데는 원래 이름을 쓰고, 순서를 매길 때만 이것을 쓴다 — 꼬리표 속 말로도 찾을 수 있어야 한다.
	 */
	private static String coreOf(String name) {
		return squeeze(withoutTags(name));
	}

	private static String withoutTags(String name) {
		return name.replaceAll("\\[[^\\]]*\\]|\\([^)]*\\)", " ");
	}

	/** 띄어쓰기와 대소문자를 무시하고 견준다. 사람은 "동궁과월지"라고 친다. */
	private static String squeeze(String text) {
		return text == null ? "" : text.replaceAll("\\s+", "").toLowerCase();
	}
}
