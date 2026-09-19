package com.peakoff.external.llm;

import java.time.Clock;
import java.time.Duration;
import java.util.Optional;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.google.common.collect.ImmutableMap;
import com.google.genai.types.Schema;
import com.google.genai.types.Type;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.time.MonthDay;
import java.time.format.DateTimeParseException;

import com.peakoff.chat.domain.AskedCondition;
import com.peakoff.chat.domain.AskedPeriod;
import com.peakoff.chat.domain.Interest;
import com.peakoff.chat.domain.IntentReader;
import com.peakoff.chat.domain.QuestionIntent;
import com.peakoff.external.kto.support.TtlCache;

/**
 * 질문에서 <b>관심사와 시점만</b> 뽑는다. 지역은 묻지 않는다.
 *
 * <h2>이 클래스가 지키는 선</h2>
 * 프롬프트에 "어느 지역을 추천할지 말하지 말라"고 적는 것으로 끝내지 않고,
 * <b>답의 모양 자체에 지역 칸을 만들지 않는다.</b> 말로만 금지하면 언젠가 넘어오지만,
 * 받을 칸이 없으면 넘어올 자리가 없다.
 *
 * <h2>질문 텍스트를 열쇠로 캐시한다</h2>
 * 예시 칩 셋은 <b>모든 사용자가 같은 문장</b>을 보낸다. 캐시가 없으면 그 세 문장에만
 * 크레딧이 계속 나간다. 의도 추출은 <b>같은 질문이면 같은 답</b>이라야 하는 자리라
 * (온도 0으로 두는 이유이기도 하다) 캐시해도 잃는 것이 없다.
 *
 * <p>⚠️ <b>지역 선택과 카드 문장은 캐시하지 않는다.</b> 그쪽은 무작위로 뽑으므로
 * 캐시하면 모두가 같은 지역을 받아 분산이 죽는다 — 대안 추천에서 "캐시는 원자료 층에만"이라고
 * 정한 것과 같은 이유다. <b>의도는 원자료 층이고 지역 선택은 판단 층이다.</b>
 *
 * <h2>실패는 전부 빈 값이다</h2>
 * 인증키 없음 · 시간 초과 · 할당량 초과 · JSON이 깨짐 — 무엇이든 {@code Optional.empty()}다.
 * 부르는 쪽이 이유를 가려 다르게 행동할 일이 없다. 원인은 로그에만 남는다.
 */
@Component
public class GeminiIntentReader implements IntentReader {

	private static final Logger log = LoggerFactory.getLogger(GeminiIntentReader.class);

	private static final ObjectMapper JSON = new ObjectMapper();

	/**
	 * 의도 캐시의 수명.
	 *
	 * <p>공사 자료 캐시(6시간)보다 길게 잡는다. 그쪽은 <b>바깥 자료가 갱신되므로</b> 짧아야 하지만,
	 * "이 문장이 무엇을 묻는가"는 시간이 지나도 달라지지 않는다.
	 */
	private static final Duration CACHE_TTL = Duration.ofHours(24);

	/**
	 * 캐시에 담을 질문 수.
	 *
	 * <p>열쇠가 <b>사용자가 친 문자열</b>이라 얼마든지 늘어날 수 있다. 상한을 넘으면
	 * 통째로 비운다({@code TtlCache}의 규칙) — 다시 물으면 그만이고, 메모리가 새는 것보다 낫다.
	 */
	private static final int CACHE_MAX = 500;

	/**
	 * 캐시 열쇠로 쓸 질문의 최대 길이이자, 모델에 보낼 질문의 최대 길이.
	 *
	 * <p>긴 글을 붙여 넣으면 <b>입력 토큰이 그만큼 청구된다.</b> 여행지를 묻는 문장이
	 * 200자를 넘을 일이 없으므로 넘는 부분은 자른다.
	 */
	private static final int MAX_QUESTION_LENGTH = 200;

	/**
	 * 무엇을 하는 자리인지, 그리고 <b>무엇을 하지 말아야 하는지</b>.
	 *
	 * <p>관심사 목록은 {@link Interest#promptOptions()}에서 가져온다 —
	 * 여기에 손으로 적어 두면 enum이 바뀔 때 프롬프트만 옛 목록을 들고 있게 된다.
	 */
	private static final String SYSTEM_INSTRUCTION = """
			너는 한국 국내 여행지 추천 서비스의 질문 분류기다.
			사용자의 질문을 읽고 아래 항목만 판단해라.

			1. relevant: 이 질문이 "어디로 여행 갈지"를 고르는 데 관한 질문인가?
			   - 여행지, 관광, 나들이, 휴가, 한적한 곳, 붐비지 않는 곳을 묻는 질문이면 true
			   - <b>어떤 조건을 달았든</b> 갈 곳을 고르려는 질문이면 true다.
			     "화장실 많은 여행지" · "주차 편한 곳" · "여자친구랑 갈 만한 데" · "경주 어때?" 모두 true
			   - 그 밖의 모든 질문(코딩, 오늘 날씨, 잡담, 특정 장소의 영업시간 등)은 false

			2. interest: 질문에서 드러난 관심사 하나. 아래 목록의 <b>영문 식별자</b>를 그대로 써라.
			   %s
			   - SHOPPING은 <b>시장·전통시장·상점</b>이다. "시장 구경" · "전통시장 가고 싶다" → SHOPPING
			     (CULTURE나 EXPERIENCE가 아니다)
			   - 관심사가 드러나지 않으면 NONE (예: "다음 주엔 어디가 여유로워요?")
			   - 애매하면 NONE. 억지로 고르지 마라
			   - 질문에 <b>직접 드러난</b> 것만 골라라. 돌려서 떠올린 것은 NONE이다.
			     "인스타 감성 사진" → NONE (문화가 아니다) · "여자친구랑" → NONE · "비 오는 날" → NONE
			   - ⚠️ <b>지역 이름에서 관심사를 추측하지 마라.</b> "경주 어때?" → NONE (역사가 아니다).
			     그 지역이 무엇으로 유명한지는 네가 판단할 일이 아니다
			   - relevant가 false면 NONE

			3. 기간: 질문이 가리키는 때를 <b>조각으로</b> 답해라.
			   ⚠️ 날짜를 계산하지 마라. 오늘이 며칠인지 너는 모른다.
			      "3주 뒤"에서 3을 꺼내기만 해라. 날짜는 서버가 만든다.

			   periodAnchor: WEEK | MONTH | DATE | NONE
			   periodOffset: 이번=0, 다음=1, "3주 뒤"=3 (상대로 말했을 때만)
			   periodPart:   WEEKEND | EARLY | MID | LATE | WHOLE
			   periodMonth:  달을 <b>이름으로</b> 말했을 때 그 달 (예: "10월" → 10)
			   periodDate:   "MM-DD" (DATE일 때만. 예: "09-12")

			   ⚠️ 달을 이름으로 말했으면(10월) periodMonth에 10을 넣고 periodOffset은 비워라.
			      "몇 달 뒤인지" 계산하지 마라 — 오늘이 몇 월인지 너는 모른다.

			   보기)
			     "이번 주말"    → WEEK  0 WEEKEND
			     "3주 뒤 주말"  → WEEK  3 WEEKEND
			     "다음 주"      → WEEK  1 WHOLE
			     "이번 달 말"   → MONTH 0 LATE
			     "다음 달 중순" → MONTH 1 MID
			     "10월 중순"    → MONTH   MID   (periodMonth=10)
			     "9월 12일"     → DATE  (periodDate="09-12")
			     "내년 여름"    → NONE  (달력으로 셀 수 없다)

			   - 때가 안 드러나면 NONE (예: "한적한 바다 여행지 없나요?")
			   - "단풍철"·"추석 연휴"처럼 <b>달력으로 셀 수 없는 이름</b>도 NONE.
			     지어내지 마라
			   - <b>예측이 가능한 기간인지는 판단하지 마라.</b> 그건 서버가 정한다

			4. horizonDays: NONE으로 흘려보낸 먼 훗날만 어림잡아라. 대략 며칠 뒤인가.
			   - 때가 안 드러났으면 null
			   - "두 달 뒤" 60, "내년 여름" 300 정도의 어림수면 된다

			5. condition: 질문에 관심사·기간 <b>말고</b> 다른 조건이 달려 있으면 그 종류 하나.
			   아래 목록의 <b>영문 식별자</b>를 그대로 써라.
			   %s
			   - 그런 조건이 없으면 NONE. 대부분의 질문이 NONE이다
			     (예: "한적한 바다 여행지 없나요?" → NONE · "다음 주말 맛집 여행" → NONE)
			   - 관심사와 함께 달려 있어도 적어라.
			     "여자친구랑 다음 주말 바다" → interest=WATER, 기간=WEEK 1 WEEKEND, condition=COMPANION
			   - 여러 개면 가장 앞에 나온 하나만
			   - "한적한"·"조용한"·"사람 적은"·"붐비지 않는"은 조건이 아니다(이 서비스가 원래 하는 일이다) → NONE
			   - ⚠️ 질문이 <b>한적함·조용함·여유·쉼을 직접 원하면</b> 다른 조건이 함께 있어도 NONE이다.
			     그것이 이 서비스가 답하는 바로 그 질문이다.
			     "혼자 조용히 쉬다 오고 싶어" → NONE · "여자친구랑 사람 없는 곳" → NONE ·
			     "부모님 모시고 한적한 데" → NONE
			   - relevant가 false면 NONE

			⚠️ 절대 지키기:
			- 지역이나 장소 이름을 답하지 마라. 어디를 추천할지는 서버가 정한다.
			- 목록에 없는 관심사를 지어내지 마라.
			- 설명하지 말고 JSON만 출력해라.
			""".formatted(Interest.promptOptions(), AskedCondition.promptOptions());

	private final GeminiClient client;
	private final LlmProperties properties;
	private final TtlCache<QuestionIntent> cache;

	public GeminiIntentReader(GeminiClient client, LlmProperties properties, Clock clock) {
		this.client = client;
		this.properties = properties;
		this.cache = new TtlCache<>(clock, CACHE_TTL, CACHE_MAX);
	}

	@Override
	public boolean isAvailable() {
		return client.isConfigured();
	}

	@Override
	public Optional<QuestionIntent> read(String question) {
		if (!client.isConfigured() || question == null || question.isBlank()) {
			return Optional.empty();
		}

		String asked = trim(question);
		try {
			/*
			 * 열쇠는 다듬은 문장이다. "식도락 여행하기 좋은 곳"과 "식도락 여행하기 좋은 곳?"이
			 * 다른 열쇠가 되면, 사람마다 조금씩 다르게 치는 만큼 캐시가 헛돈다.
			 *
			 * TtlCache는 실패를 60초 기억한다. LLM이 죽어 있는 동안 같은 질문으로
			 * 계속 두드리는 것을 막아 주는데, 이 자리에서는 그것이 곧 크레딧이다.
			 */
			return Optional.of(cache.get(cacheKey(asked), ignored -> extract(asked)));
		}
		catch (RuntimeException e) {
			// LlmUnavailableException과 캐시 백오프가 모두 여기로 온다. 부르는 쪽은 폴백한다.
			return Optional.empty();
		}
	}

	/** 실제 호출. <b>캐시가 비었을 때만</b> 여기까지 온다. */
	private QuestionIntent extract(String question) {
		/*
		 * 카드 문장보다 긴 상한을 쓴다. 이쪽이 늦으면 카드가 통째로 사라지기 때문이다
		 * (LlmProperties.DEFAULT_INTENT_TIMEOUT 주석).
		 */
		String raw = client.json(SYSTEM_INSTRUCTION, question, schema(), properties.intentTimeout());
		try {
			JsonNode node = JSON.readTree(raw);
			boolean relevant = node.path("relevant").asBoolean(false);
			if (!relevant) {
				return QuestionIntent.OFF_TOPIC;
			}
			/*
			 * 모델이 목록에 없는 값을 줄 수 있다. Interest.of가 그것을 NONE으로 흘려보낸다 —
			 * 관심사를 못 읽어도 "한적한 곳"은 여전히 답할 수 있으므로,
			 * 여기서 예외를 던져 질문 전체를 버리는 것은 과하다.
			 */
			return new QuestionIntent(
					true, Interest.of(node.path("interest").asText("")),
					horizonDays(node), period(node),
					// 모르는 값 · 빠진 칸은 NONE으로 흐른다 — 그때는 예전과 똑같이 답한다
					AskedCondition.of(node.path("condition").asText("")));
		}
		catch (Exception e) {
			/*
			 * 스키마를 걸어 두었으므로 드물지만, 모양이 어긋난 답이 오면 여기다.
			 * 던져야 TtlCache가 실패로 기억하고 백오프가 걸린다 — 깨진 답을 캐시에 담으면
			 * 24시간 동안 같은 질문에 같은 오답을 준다.
			 */
			log.warn("의도 추출 응답을 읽지 못했습니다. 응답={}", abbreviate(raw));
			throw new LlmUnavailableException("의도 추출 응답의 모양이 어긋났습니다.", e);
		}
	}

	/**
	 * 시점을 며칠로 읽었는가.
	 *
	 * <p>⚠️ <b>없는 것과 0은 다르다.</b> 시점이 안 드러난 질문은 창과 견주지 않고
	 * 그냥 지금 기간으로 답해야 하는데, 0으로 뭉치면 "오늘을 물었다"가 되어
	 * 뜻이 달라진다. 숫자가 아닌 답(null·빈 문자열·"모름")은 전부 없는 것으로 본다.
	 */
	private static Integer horizonDays(JsonNode node) {
		JsonNode horizon = node.path("horizonDays");
		return horizon.isIntegralNumber() ? horizon.asInt() : null;
	}

	/**
	 * 기간 조각을 모은다.
	 *
	 * <p>⚠️ <b>모르는 값은 전부 NONE으로 흘린다.</b> 모델이 목록에 없는 말을 지어내거나
	 * 날짜 모양이 어긋나면, 그 질문만 기간 없이 답하면 된다 — 예외를 던져
	 * <b>질문 전체를 버리는 것</b>은 과하다. {@code Interest.of}가 하는 것과 같은 태도다.
	 */
	private static AskedPeriod period(JsonNode node) {
		AskedPeriod.Anchor anchor = enumOf(
				AskedPeriod.Anchor.class, node.path("periodAnchor").asText(""));
		if (anchor == null || anchor == AskedPeriod.Anchor.NONE) {
			return AskedPeriod.NONE;
		}
		AskedPeriod.Part part = enumOf(AskedPeriod.Part.class, node.path("periodPart").asText(""));
		JsonNode month = node.path("periodMonth");
		return new AskedPeriod(
				anchor,
				node.path("periodOffset").asInt(0),
				part == null ? AskedPeriod.Part.WHOLE : part,
				month.isIntegralNumber() ? month.asInt() : null,
				monthDay(node.path("periodDate").asText("")));
	}

	private static <E extends Enum<E>> E enumOf(Class<E> type, String raw) {
		try {
			return Enum.valueOf(type, raw.trim().toUpperCase());
		}
		catch (IllegalArgumentException | NullPointerException e) {
			return null;
		}
	}

	/** {@code "09-12"}. 연도는 서버가 정하므로 월·일만 읽는다. */
	private static MonthDay monthDay(String raw) {
		try {
			return MonthDay.parse("--" + raw.trim());
		}
		catch (DateTimeParseException e) {
			return null;
		}
	}

	/**
	 * 받을 JSON의 모양.
	 *
	 * <p>⚠️ <b>지역을 담을 칸이 없다.</b> 이 스키마가 곧 "LLM이 할 수 있는 일"의 경계다.
	 * 시점도 <b>숫자 하나</b>일 뿐이라 "언제가 좋다"는 판단이 들어올 자리가 없다.
	 *
	 * <p>{@code horizonDays}는 <b>required가 아니다.</b> 시점이 안 드러난 질문이 대부분인데
	 * 반드시 채우라고 하면 모델이 아무 숫자나 지어낸다 — 그 순간 "사람 적은 바다"가
	 * 몇 달 뒤 질문으로 둔갑한다.
	 */
	private static Schema schema() {
		return Schema.builder()
				.type(Type.Known.OBJECT)
				.properties(ImmutableMap.of(
						"relevant", Schema.builder().type(Type.Known.BOOLEAN).build(),
						"interest", Schema.builder().type(Type.Known.STRING).build(),
						"horizonDays", Schema.builder().type(Type.Known.INTEGER).nullable(true).build(),
						/*
						 * 가릴 수 없는 조건의 종류(2026-09-20). 닫힌 목록에서 고르는 문자열 하나라
						 * 여기에도 지역이나 이유가 들어올 자리는 없다. required가 아니다 — 빠지면 NONE이다.
						 */
						"condition", Schema.builder().type(Type.Known.STRING).nullable(true).build(),
						/*
						 * 기간 조각. ⚠️ 여기도 <b>required가 아니다</b> — 때가 안 드러난
						 * 질문이 대부분인데 반드시 채우라고 하면 모델이 아무 때나 지어낸다.
						 * 그 순간 "사람 적은 바다"가 특정 주말의 질문으로 둔갑한다.
						 */
						"periodAnchor", Schema.builder().type(Type.Known.STRING).nullable(true).build(),
						"periodOffset", Schema.builder().type(Type.Known.INTEGER).nullable(true).build(),
						"periodPart", Schema.builder().type(Type.Known.STRING).nullable(true).build(),
						"periodMonth", Schema.builder().type(Type.Known.INTEGER).nullable(true).build(),
						"periodDate", Schema.builder().type(Type.Known.STRING).nullable(true).build()))
				.required("relevant", "interest")
				.build();
	}

	/** 앞뒤 공백을 걷고 너무 긴 질문은 자른다. 자르는 이유는 토큰이 곧 돈이라서다. */
	private static String trim(String question) {
		String squeezed = question.strip();
		return squeezed.length() > MAX_QUESTION_LENGTH
				? squeezed.substring(0, MAX_QUESTION_LENGTH)
				: squeezed;
	}

	/**
	 * 캐시 열쇠.
	 *
	 * <p>공백을 하나로 줄이고 소문자로 바꾸고 끝의 물음표·마침표를 뗀다.
	 * 같은 질문을 조금씩 다르게 치는 것까지 같은 열쇠로 모으기 위해서다.
	 */
	private static String cacheKey(String question) {
		return question.replaceAll("\\s+", " ")
				.toLowerCase()
				.replaceAll("[?!.\\s]+$", "");
	}

	private static String abbreviate(String text) {
		if (text == null) {
			return "(없음)";
		}
		return text.length() > 200 ? text.substring(0, 200) + "…" : text;
	}
}
