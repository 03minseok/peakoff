package com.peakoff.chat.domain;

import java.time.YearMonth;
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
	 * @param interest    질문의 관심사. 없으면 관심사 줄이 없다
	 * @param picked      뽑힌 순서의 지역
	 * @param llmLines    모델이 쓴 관심사 문장. 검증에 걸리면 템플릿이 선다
	 * @param fewVisitors 방문 규모가 중앙값 아래인 지역 — 이 지역에만 방문 규모 줄이 붙는다
	 * @param scaleMonth  그 방문 규모가 어느 달의 실적인지. 모르면 {@code null}
	 */
	public static List<RegionCard> of(Interest interest, List<RegionProfile> picked,
			Map<SupportedRegion, String> llmLines, Set<SupportedRegion> fewVisitors, YearMonth scaleMonth) {
		String template = CardLineTemplate.interestLine(interest);
		List<RegionCard> cards = new ArrayList<>();
		for (RegionProfile profile : picked) {
			boolean fewVisited = fewVisitors != null && fewVisitors.contains(profile.region());
			String line = null;
			CardLineSource source = null;
			String scaleLine = null;
			if (template != null && fewVisited) {
				/*
				 * 두 사실을 한 문장으로(2026-09-16). 이 자리에서는 모델 문장을 쓰지 않는다 — 모델은 방문 규모를
				 * 모르고(넘기지 않는다), 남이 쓴 문장 뒤에 절을 이어 붙이면 문법이 깨진다. 템플릿이 한 문장을 맡는다.
				 * /lines 경로도 같은 규칙을 지나므로 갈아끼워도 같은 문장이 돌아온다.
				 */
				line = CardLineTemplate.combinedLine(interest, scaleMonth);
				source = CardLineSource.TEMPLATE;
			}
			else if (template != null) {
				String written = llmLines == null ? null : llmLines.get(profile.region());
				boolean usable = isUsable(written, profile.region());
				line = usable ? written.strip() : template;
				source = usable ? CardLineSource.LLM : CardLineSource.TEMPLATE;
			}
			else if (fewVisited) {
				scaleLine = CardLineTemplate.fewVisitorsLine(scaleMonth);
			}
			cards.add(new RegionCard(profile.region(), line, source, scaleLine, profile.calmShare()));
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
