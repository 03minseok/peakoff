package com.peakoff.chat.domain;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

import com.peakoff.place.domain.SupportedRegion;

/**
 * 뽑힌 지역을 카드로 만든다. <b>"계산하지 않은 것을 근거로 말하지 않는다"를 지키는 마지막 자리</b>다 —
 * 모델이 무엇을 돌려주든 카드에 오를 수 있는 문장은 {@link #isUsable}을 통과한 것뿐이다.
 */
public final class RegionCards {

	/** 350px 칸에서 두 줄을 넘기지 않는 길이. */
	private static final int MAX_LINE_LENGTH = 40;

	private static final Pattern HAS_DIGIT = Pattern.compile("\\d");

	private static final Set<String> BANNED_WORDS = Set.of(
			// 시점을 주장하는 말 — 우리가 아는 것은 창 안의 예측뿐이다
			"지금", "현재", "실시간", "오늘", "요즘",
			"이번 주", "이번주", "이번 달", "이번달",
			// 모델에게 사람 수를 넘기지 않는다 — 방문 규모는 공사 실측으로 서버 템플릿만 말한다
			"방문객", "관광객", "인파", "유명",
			"다른 지역보다", "덜 붐", "더 한적", "더 한산", "사람이 적", "사람 적",
			// 혼잡을 주장하는 말(2026-09-15) — 이 문장에는 혼잡 정보를 넘기지 않는다. 붐비는 기간은 챗봇의 앞말이 말한다
			"한적", "한산", "붐", "여유");

	private RegionCards() {
	}

	/**
	 * @param interest 질문의 관심사. 없으면 관심사 절이 없다
	 * @param picked   뽑힌 순서의 지역. {@code calmShare}가 한적 절을 정한다
	 * @param llmLines 모델이 쓴 관심사 문장. 검증에 걸리면 템플릿이 선다.
	 *                 <b>한적 절이 붙는 지역에는 쓰지 않는다</b> — 모델은 혼잡 정보를 받지 않으므로 그 절을 쓸 수 없고,
	 *                 모델 문장 뒤에 절을 이어 붙이면 문법이 깨진다. 그 지역은 템플릿 한 문장이다
	 */
	public static List<RegionCard> of(Interest interest, List<RegionProfile> picked,
			Map<SupportedRegion, String> llmLines) {
		boolean hasInterest = interest != null && interest.filtersRegions();
		List<RegionCard> cards = new ArrayList<>();
		for (RegionProfile profile : picked) {
			boolean calm = profile.calmShare() != null && !profile.isMostlyCrowded();
			String line;
			CardLineSource source;
			if (hasInterest && !calm) {
				String written = llmLines == null ? null : llmLines.get(profile.region());
				boolean usable = isUsable(written, profile.region());
				line = usable ? written.strip() : CardLineTemplate.line(interest, false);
				source = usable ? CardLineSource.LLM : CardLineSource.TEMPLATE;
			}
			else {
				line = CardLineTemplate.line(interest, calm);
				source = line == null ? null : CardLineSource.TEMPLATE;
			}
			cards.add(new RegionCard(profile.region(), line, source, profile.calmShare()));
		}
		return List.copyOf(cards);
	}

	/** 모델 문장을 카드에 올려도 되는가. 길이 · 숫자 · 금칙어 · 다른 지역 이름을 본다. */
	static boolean isUsable(String line, SupportedRegion own) {
		if (line == null) {
			return false;
		}
		String trimmed = line.strip();
		if (trimmed.isEmpty() || trimmed.length() > MAX_LINE_LENGTH) {
			return false;
		}
		if (HAS_DIGIT.matcher(trimmed).find()) {
			return false;
		}
		for (String banned : BANNED_WORDS) {
			if (trimmed.contains(banned)) {
				return false;
			}
		}
		for (SupportedRegion other : SupportedRegion.values()) {
			if (other == own) {
				continue;
			}
			if (mentions(trimmed, other)) {
				return false;
			}
		}
		return true;
	}

	private static boolean mentions(String line, SupportedRegion region) {
		return line.contains(region.displayName())
				|| line.contains(region.shortName())
				|| line.contains(bareName(region));
	}

	/** "서귀포시" → "서귀포". 사람은 접미사를 떼고 쓴다. 두 글자 이름은 그대로 둔다. */
	private static String bareName(SupportedRegion region) {
		String name = region.shortName();
		if (name.length() > 2 && (name.endsWith("시") || name.endsWith("군"))) {
			return name.substring(0, name.length() - 1);
		}
		return name;
	}
}
