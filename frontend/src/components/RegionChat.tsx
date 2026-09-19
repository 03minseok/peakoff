import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { FormEvent, ReactNode } from 'react'
import { Link } from 'react-router'
import { ApiRequestError, askRegionChat, fetchChatStatus } from '../services/api'
import type { ChatAnswer } from '../types/api'
import { BrandMark } from './BrandMark'
import { ChevronRight } from './icons'

/**
 * 홈의 "어디로 갈지 물어보기".
 *
 * <h3>이 자리가 채우는 구멍</h3>
 * 지금까지 서비스는 <b>사용자가 지역을 이미 정했다고 전제</b>했다. 그런데 여행 계획의
 * 첫 결정은 "어디 갈까"다. 지역이 열하나가 되면서 이 자리가 의미를 갖는다.
 *
 * <p>⚠️ <b>REGION OFF가 아니다.</b> 이미 지역을 정한 사람에게 "다른 데 가라"고 하지 않는다.
 * 아직 정하지 않은 사람을 위한 진입점이다.
 *
 * <h3>여러 개를 나란히 놓는 것이 핵심이다</h3>
 * 하나만 추천하면 그냥 여행지 추천이 된다. 둘~셋을 나란히 놓으면 <b>한적한 정도의 차이가
 * 눈에 보여</b> 오버투어리즘이 말 없이 드러나고, 고르는 것은 사용자다.
 *
 * <h3>⚠️ 숫자는 한적도가 아니라 비율이다</h3>
 * 카드의 %는 "이번 주 예측 중 한적한 관측의 몫"이다. 지역 평균 한적도는 열한 곳이
 * 전부 "보통"이라 배지가 서지 않았다(OPEN_DECISIONS 11-2). <b>3단계 배지를 붙이지 말 것</b> —
 * 65/35 경계는 한적도의 경계라 이 값에는 뜻이 없다.
 *
 * <h3>■ 메신저의 문법을 그대로 빌린다 (2026-09-06)</h3>
 * 처음에는 <b>검색창</b>이었다 — 입력칸 하나에 버튼 하나, 답이 오면 그 자리를 결과가
 * 통째로 덮고 "다시 물어보기"로 되돌아가는 구조. 물어보라고 말은 하는데 <b>주고받은
 * 자취가 남지 않아</b>, 방금 무엇을 물었는지도 화면이 한 줄로 되비춰 줘야 했다.
 *
 * <p>대화창으로 바꾸면 그 되비추기가 필요 없다. 내가 한 말이 오른쪽에, 답이 왼쪽에
 * 쌓이는 것을 모르는 사람이 없다 — <b>설명이 필요 없는 것이 이 문법의 값어치</b>다.
 * 말풍선·꼬리 잘린 모서리·프로필·시각·바닥에 붙은 입력 막대까지, 메신저에서 눈에 익은
 * 배치를 그대로 따른다.
 *
 * <p>⚠️ <b>색까지 빌려오지는 않는다.</b> 노란 말풍선을 쓰면 남의 브랜드가 우리 홈에
 * 앉는다. 내 말풍선은 브랜드 틸이고 글자는 잉크다({@code text-fg}) — 밝은 틸 위에
 * 흰 글자는 2.2:1이라 읽히지 않는다(CLAUDE.md 팔레트 규칙).
 *
 * <h3>⚠️ 다시 그려질 때 다시 묻지 않는다</h3>
 * 주고받은 말을 상태에 담아 둔다. 서버가 매번 새로 뽑으므로, 리렌더마다 물으면
 * <b>사용자가 방금 본 지역을 다시 찾지 못한다.</b> 새로 뽑는 것은 사용자가
 * 직접 한 번 더 물었을 때뿐이다.
 */

/**
 * 무엇을 물어볼 수 있는지 알려주면서 서비스 성격도 함께 전한다.
 *
 * <p><b>둘만 둔다</b> (2026-09-06). 셋이었을 때는 입력칸 위가 칩으로 꽉 차서,
 * 예시가 <b>고르는 메뉴</b>처럼 보였다 — 직접 물어보라고 만든 자리인데 물어볼 마음이
 * 들기 전에 목록부터 눈에 들어온다.
 *
 * <p>남긴 둘이 이 서비스가 답할 수 있는 <b>양 끝</b>이다 — 관심사가 있는 질문(바다)과
 * 관심사 없이 한적한 곳만 찾는 질문. 그 사이는 사용자가 알아서 채운다.
 *
 * <p><b>하나에는 기간을 넣는다</b> (2026-09-08). 예시는 "무엇을 물어도 되는지"를
 * 알려주는 자리인데, 둘 다 기간이 없으면 <b>기간을 물어도 된다는 것을 아무도 모른다.</b>
 * 서버가 "다음 주"를 실제 날짜로 바꿔 그 며칠만 세는데, 그 기능이 화면에서 보이지 않았다.
 *
 * <p>⚠️ 한때 <b>기간을 일부러 뺐다</b>(2026-09-07). 그때는 서버가 예측 전체(24~30일)로만
 * 답해서, 칩이 이레를 물으면 <b>묻지 않은 기간의 답</b>이 돌아왔기 때문이다.
 * 그 이유는 사라졌다 — 이제 물어본 기간만 센다.
 *
 * <p>"다음 주"를 고른 이유는 <b>언제 눌러도 창 안</b>이라서다. 아무리 멀어야 이레 뒤이고
 * 예측은 24~30일까지 닿는다. "다음 달"이었다면 어떤 날에는 "아직 예측이 나오지
 * 않았어요"가 떠서, 예시가 <b>막히는 것을 보여주는 꼴</b>이 된다.
 */
/**
 * 빈 입력창 앞에 세우는 예시. 무엇을 물어도 되는지를 이것으로 말한다.
 *
 * ⚠️ **서버가 부팅 때 이 질문들의 의도를 미리 뽑아 캐시에 넣는다**(`ChatWarmer.EXAMPLE_QUESTIONS`).
 * 의도 추출이 3.5~5초라 데워 두면 예시를 누른 사람만은 그만큼을 건너뛴다. 글자가 하나라도
 * 갈리면 캐시 열쇠가 달라져 **데운 것이 쓰이지 않는다** — 여기를 고치면 저기도 고칠 것.
 * 어긋나도 고장은 아니고 그 칩만 예전처럼 느려진다.
 */
const EXAMPLES = ['한적한 바다 여행지 없나요?', '다음 주엔 어디가 여유로워요?']

/**
 * 답을 받은 뒤 입력을 잠그는 시간(초).
 *
 * <p>서버 제한만 있으면 <b>눌렀는데 에러가 떠서</b> 경험이 나쁘다. 막힐 것을 미리 막는다.
 * 3초는 "연달아 누르는 것"만 걸리고 "생각하고 다시 묻는 것"은 안 걸리는 선이다.
 */
const COOLDOWN_SECONDS = 3

/**
 * 이스터에그. <b>서버로 보내지 않고 화면이 바로 답한다.</b>
 *
 * <h3>왜 화면인가</h3>
 * 서버의 답에는 <b>봇이 말할 자유 문장 칸이 없다</b> — {@code basis}·{@code interest}·
 * {@code cards}뿐이라, 이 한마디를 서버에서 내려보내려면 응답 모양을 이스터에그 하나 때문에
 * 넓혀야 한다. 게다가 그 말은 여행지 질문이 아니라 {@code OFF_TOPIC}으로 갈려
 * <b>"여행지를 고르는 질문에 답할 수 있어요"</b>라고 딱딱하게 거절당한다.
 *
 * <p>화면에서 가로채면 <b>LLM 호출이 0</b>이라 크레딧도 하루 상한도 쓰지 않는다.
 * 장난 한 번에 진짜 질문 하나 분량의 상한이 깎이면 아깝다.
 *
 * <p>⚠️ <b>쿨다운을 걸지 않는다.</b> 그 잠금은 <b>서버를 부르는 것</b>을 막으려고 있는데
 * 이 길은 서버에 닿지 않는다. 쿨다운 중에도 되고, 이 답이 다음 잠금을 만들지도 않는다.
 */
/**
 * 둘이다. <b>걸리는 방식이 다르다.</b>
 *
 * <ul>
 *   <li>{@code EXACT} — 그 말<b>만</b> 쳤을 때. "뽕가현"</li>
 *   <li>{@code NAME} — 질문 <b>어디에든</b> 그 이름이 들어 있을 때. "가현이랑 갈만한 곳 추천해줘"도 걸린다.
 *       말풍선 둘로 답한다 — 되묻듯 받아 주고, 이어서 한마디. 다만 "뽕가현"이 들어 있으면 이쪽이 아니다
 *       ("뽕가현"에도 "가현"이 들어 있어, 안 가르면 위의 것이 영영 안 걸린다)</li>
 * </ul>
 */
const EASTER_EGG_EXACT = { name: '뽕가현', replies: ['뽕가현 보고싶어'] } as const
const EASTER_EGG_NAME = {
  name: '가현',
  replies: ['가현이랑 갈만한 곳!!', '가현이랑 같이 가면 어디든 재밌고 행복하다ㅏㅏ'],
} as const

/** 답이 곧바로 튀어나오면 사람이 아니라 자판기다. 점 셋을 잠깐 띄우는 시간(ms). */
const EASTER_EGG_DELAY = 700

/**
 * 이스터에그에 걸렸는가. 맞으면 답할 말풍선들을, 아니면 null을 돌려준다.
 *
 * <p>문장부호와 웃음(ㅋㅎ)을 떼고 견준다 — "뽕가현!!"이나 "뽕가현ㅋㅋ"으로 쳤는데
 * 안 걸리면, 숨겨 둔 것을 찾아낸 사람이 <b>못 찾은 것으로 안다.</b>
 *
 * <p>"뽕가현"이 들어 있는데 그 말만 친 것은 아니면("뽕가현 어디 갔어") 어느 쪽에도 걸리지 않고
 * 보통 질문으로 서버에 간다 — 예전과 같다.
 */
function easterEggReplies(text: string): readonly string[] | null {
  const said = text.replace(/[\s!?.~,ㅋㅎ]/g, '')
  if (said === EASTER_EGG_EXACT.name) {
    return EASTER_EGG_EXACT.replies
  }
  if (said.includes(EASTER_EGG_NAME.name) && !said.includes(EASTER_EGG_EXACT.name)) {
    return EASTER_EGG_NAME.replies
  }
  return null
}

/**
 * 주고받은 말 한 마디.
 *
 * <p>카드 답도 <b>같은 목록에 담는다.</b> 결과를 따로 두면 대화가 끊겨 "답이 화면을
 * 덮는" 예전 구조로 되돌아간다 — 카드는 말풍선의 한 종류일 뿐이다.
 */
type Message =
  | { id: number; role: 'user'; at: string; kind: 'text'; text: string }
  | { id: number; role: 'bot'; at: string; kind: 'text'; text: string }
  | { id: number; role: 'bot'; at: string; kind: 'cards'; answer: ChatAnswer }

/** 메신저처럼 <b>오전/오후 h:mm</b>. 초는 적지 않는다 — 대화에서 초는 뜻이 없다. */
function stamp(): string {
  return new Date().toLocaleTimeString('ko-KR', { hour: 'numeric', minute: '2-digit' })
}

let nextId = 0

function textMessage(role: 'user' | 'bot', text: string): Message {
  nextId += 1
  return { id: nextId, role, at: stamp(), kind: 'text', text }
}

export function RegionChat() {
  const [enabled, setEnabled] = useState<boolean | null>(null)
  /**
   * 어느 기간을 본다고 적을지. <b>서버가 정한다</b> — 예측 창은 24~30일 사이에서
   * 실제로 변했고, 화면이 문구를 들고 있으면 창이 늘 때 둘이 어긋난다.
   */
  const [basis, setBasis] = useState('예측이 나온 기간')
  const [question, setQuestion] = useState('')
  const [asking, setAsking] = useState(false)
  /* 인사말은 처음 한 번만 만든다. 매 렌더마다 새로 만들면 시각이 계속 갱신된다. */
  const [messages, setMessages] = useState<Message[]>(() => [
    /*
      ⚠️ 인사말에 <b>기간을 적지 않는다.</b> 이 말풍선은 status가 오기 전에 만들어지므로
      기간을 쓰려면 나중에 고쳐 써야 하는데, 이미 뜬 말풍선의 글자가 바뀌는 것은
      대화에서 일어나지 않는 일이다. 기간은 머리글이 말한다.
    */
    textMessage('bot', '안녕하세요! 예측 자료를 보고 한적한 여행지를 찾아드려요.'),
    textMessage('bot', '어떤 여행을 하고 싶으세요?'),
  ])
  /** 남은 잠금 시간(초). 0이면 풀린 상태다. */
  const [cooldown, setCooldown] = useState(0)

  const inputRef = useRef<HTMLInputElement>(null)
  const logRef = useRef<HTMLDivElement>(null)
  /* 이스터에그의 뜸 들이기. 화면을 떠나면 취소해야 사라진 컴포넌트에 답이 꽂히지 않는다 */
  const eggTimer = useRef<number | null>(null)

  useEffect(
    () => () => {
      if (eggTimer.current !== null) {
        window.clearTimeout(eggTimer.current)
      }
    },
    [],
  )

  /* 챗봇을 켤 수 있는지는 처음 한 번만 묻는다. 글을 치는 도중에 화면이 바뀌면 안 된다. */
  useEffect(() => {
    const controller = new AbortController()
    fetchChatStatus(controller.signal)
      .then((status) => {
        setEnabled(status.enabled)
        if (status.basis) {
          setBasis(status.basis)
        }
      })
      .catch(() => setEnabled(false))
    return () => controller.abort()
  }, [])

  /* 잠금이 1초씩 풀린다. 남은 초를 화면에 적어 사용자가 기다릴 이유를 알게 한다. */
  useEffect(() => {
    if (cooldown <= 0) {
      return
    }
    const timer = window.setTimeout(() => setCooldown((left) => left - 1), 1000)
    return () => window.clearTimeout(timer)
  }, [cooldown])

  /*
   * 새 말이 붙으면 바닥으로 따라 내려간다. 메신저에서 <b>가장 최근 말이 안 보이는 것</b>은
   * 고장으로 읽힌다 — 답이 왔는데 화면은 그대로인 것처럼 보인다.
   */
  useEffect(() => {
    const log = logRef.current
    if (log) {
      log.scrollTop = log.scrollHeight
    }
  }, [messages, asking])

  const ask = async (text: string) => {
    const trimmed = text.trim()
    if (!trimmed || asking) {
      return
    }

    /*
     * 이스터에그가 <b>쿨다운 검사보다 앞</b>에 있다. 그 잠금은 서버를 부르는 것을
     * 막으려고 있는데 이 길은 서버에 닿지 않는다 — 위 이스터에그 주석 참고.
     */
    const eggReplies = easterEggReplies(trimmed)
    if (eggReplies !== null) {
      setQuestion('')
      setMessages((prev) => [...prev, textMessage('user', trimmed)])
      setAsking(true)
      /*
       * 말풍선이 여럿이면 <b>하나씩 뜸을 들여</b> 띄운다. 한꺼번에 뜨면 한 사람이 이어서 하는 말이 아니라
       * 미리 써 둔 글을 붙여 넣은 것처럼 보인다. 점 셋은 마지막 말이 뜰 때까지 남는다.
       * 타이머는 하나만 들고 다닌다 — 화면을 떠날 때 취소할 것이 늘 지금 기다리는 그 하나다.
       */
      const say = (index: number) => {
        eggTimer.current = window.setTimeout(() => {
          setMessages((prev) => [...prev, textMessage('bot', eggReplies[index])])
          if (index + 1 < eggReplies.length) {
            say(index + 1)
          } else {
            setAsking(false)
            eggTimer.current = null
          }
        }, EASTER_EGG_DELAY)
      }
      say(0)
      return
    }

    if (cooldown > 0) {
      return
    }
    setAsking(true)
    setQuestion('')
    setMessages((prev) => [...prev, textMessage('user', trimmed)])
    try {
      const answer = await askRegionChat(trimmed)
      nextId += 1
      const id = nextId
      setMessages((prev) => [...prev, { id, role: 'bot', at: stamp(), kind: 'cards', answer }])
      setCooldown(COOLDOWN_SECONDS)
      // 카드는 첫 응답으로 완결된다. 문장을 뒤따라 갈아끼우던 요청(/regions/lines)은 2026-09-16에 없앴다.
    } catch (error) {
      /*
       * 429면 서버가 몇 초 뒤에 되는지 알려준다. 그 초만큼 잠근다 —
       * 화면이 짐작하면 너무 일찍 풀려 다시 막히거나, 너무 늦게 풀려 쓸 수 있는데 막아 둔다.
       */
      const throttled = error instanceof ApiRequestError && error.code === 'TOO_MANY_REQUESTS'
      setCooldown(
        throttled ? ((error as ApiRequestError).retryAfterSeconds ?? 60) : COOLDOWN_SECONDS,
      )
      setMessages((prev) => [
        ...prev,
        textMessage(
          'bot',
          throttled
            ? '질문이 몰리고 있어요. 잠시 뒤에 다시 물어봐 주세요.'
            : '지금은 답을 찾지 못했어요. 잠시 뒤에 다시 물어봐 주세요.',
        ),
      ])
    } finally {
      setAsking(false)
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    void ask(question)
  }

  /* 아직 모르는 동안에는 자리만 잡아 둔다. 깜빡이며 나타났다 사라지지 않게. */
  if (enabled === null) {
    return <section className="min-h-40" aria-hidden="true" />
  }

  /*
   * 챗봇이 꺼져 있다. 인증키가 없거나 하루 상한에 닿았다 — 사용자가 할 수 있는 일은
   * 어느 쪽이나 같으므로 이유를 가르지 않고 <b>기존 설문으로 안내</b>한다.
   *
   * <p>꺼져 있어도 <b>대화창 모양은 지킨다.</b> 입력 막대만 없을 뿐이라, 왜 말을 못 거는지가
   * 화면 자체로 설명된다.
   */
  if (!enabled) {
    return (
      <div className="flex min-h-0 flex-1 flex-col gap-3">
        <Header basis={basis} />
        <div className="bg-bg flex min-h-[236px] flex-1 flex-col gap-3 rounded-[18px] p-3">
          <BotRow head tail at={stamp()}>
            <Bubble side="bot">지금은 질문을 받을 수 없어요.</Bubble>
            <Bubble side="bot">대신 몇 가지 물음에 답해 주시면 코스를 만들어 드릴게요.</Bubble>
          </BotRow>
          <Link
            to="/recommend"
            className="press bg-brand hover:bg-brand-hover text-fg rounded-ui mt-auto inline-flex h-11 items-center justify-center px-4 text-[14px] font-semibold no-underline"
          >
            설문으로 코스 만들기
          </Link>
        </div>
      </div>
    )
  }

  const busy = asking || cooldown > 0
  /* 예시는 <b>아직 말을 안 건 사람</b>에게만 보인다. 대화가 시작되면 자리를 비운다. */
  const fresh = messages.every((message) => message.role === 'bot')

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      <Header basis={basis} />

      {/*
        대화창. 바탕을 회백(--c-bg)으로 깔아 <b>흰 말풍선이 뜨게</b> 한다 —
        흰 카드 위에 흰 말풍선을 얹으면 테두리로만 갈려 대화로 읽히지 않는다.
      */}
      <div className="bg-bg flex min-h-0 flex-1 flex-col overflow-hidden rounded-[18px]">
        <div
          ref={logRef}
          role="log"
          aria-live="polite"
          /*
            ⚠️ <b>높이에 천장을 둔다.</b> 없으면 답 카드 셋이 붙는 순간 이 칸이 길어지고,
            나란한 격자라 <b>옆의 두 칸이 함께 늘어나</b> 아래가 통째로 흰 여백이 된다.
            천장을 두면 대화가 안에서 밀려 올라간다 — 메신저가 원래 그렇게 생겼다.

            <p>세로로 미는 상자는 괜찮다. 금지된 것은 <b>가로</b>다(CLAUDE.md).
          */
          className="no-scrollbar flex max-h-[440px] min-h-[236px] flex-1 flex-col gap-2 overflow-y-auto p-3 lg:min-h-[264px]"
        >
          {messages.map((message, index) => {
            /*
              연달아 오는 말은 <b>한 덩어리</b>로 묶는다. 프로필은 첫 줄에만, 시각은
              마지막 줄에만 붙인다 — 메신저가 다 그렇게 하고, 안 그러면 좁은 칸에서
              같은 얼굴과 같은 시각이 세 번씩 반복돼 말보다 부속이 더 눈에 띈다.
            */
            const head = index === 0 || messages[index - 1].role !== message.role
            const tail = index === messages.length - 1 || messages[index + 1].role !== message.role

            if (message.role === 'user') {
              return (
                <div key={message.id} className="chat-in flex items-end justify-end gap-1.5 pl-8">
                  {tail && <time className="text-hint flex-none text-[10px]">{message.at}</time>}
                  <Bubble side="user">{message.text}</Bubble>
                </div>
              )
            }

            return (
              <BotRow key={message.id} head={head} tail={tail} at={message.at}>
                {message.kind === 'text' ? (
                  <Bubble side="bot">{message.text}</Bubble>
                ) : (
                  <AnswerBubbles answer={message.answer} />
                )}
              </BotRow>
            )
          })}

          {/* 답을 기다리는 중. 말풍선 자리에서 점 셋이 뛴다 — 메신저의 "입력 중"이다. */}
          {asking && (
            <BotRow head tail={false}>
              <div className="bg-surface shadow-rest flex w-fit items-center gap-1 rounded-[16px] rounded-tl-[5px] px-3.5 py-3">
                <Dot delay={0} />
                <Dot delay={160} />
                <Dot delay={320} />
                <span className="sr-only">답을 찾고 있어요</span>
              </div>
            </BotRow>
          )}
        </div>

        {/*
          입력 막대. <b>대화 바탕 위에 그대로 앉는다.</b>
          ⚠️ 화면 바닥이 아니라 <b>카드 안쪽 바닥</b>이다 — position:fixed를 쓰지 않으므로
          모바일 브라우저의 도구막대와 자리를 다투지 않는다(CLAUDE.md).

          <p>■ <b>흰 띠였다가 걷어냈다</b> (2026-09-06)

          <p>메신저처럼 바닥에 흰 띠를 깔았더니, 그 흰색이 <b>카드(흰색)와 이어져</b>
          대화창의 아래 모서리가 사라졌다 — 위는 둥근데 아래는 직각으로 잘린 것처럼 보였다.
          둥글리기는 멀쩡히 걸려 있었고, <b>같은 색끼리 만나 경계가 없어진 것</b>이다.

          <p>바탕을 비우면 회백이 그대로 비쳐 대화창이 <b>한 덩어리</b>로 닫힌다.
          대신 입력칸 자체를 흰색으로 올려 세운다 — 회백 위의 흰 칸은 그 자체로
          "여기에 쓴다"로 읽히고, 회백 위의 회백(fill)은 눌린 자국처럼만 보였다.

          <p>⚠️ <b>구분선을 긋지 않는다.</b> 흰 칸이 이미 제 윤곽으로 서 있어서, 선까지
          더하면 한 덩어리로 닫아 놓은 대화창을 다시 둘로 자른다.
        */}
        {/*
          ⚠️ <b>{@code relative z-10}이다</b> (2026-09-20). 입력칸의 초점 링(전역 :focus-visible — 2px 선 + 2px 간격)은
          칸 위로 4px 나오는데, 위 대화 영역의 말풍선이 등장 애니메이션 때문에 따로 떠서 그려져 그 링의 윗변을 덮었다.
          입력 막대를 한 층 올려 링이 말풍선 위에 서게 한다 — 초점이 어디 있는지는 가려지면 안 되는 표시다.
        */}
        <div className="relative z-10 flex flex-col gap-2 p-2.5 pt-0">
          {/*
            예시 질문. 빈 입력창만 두면 무엇을 물어도 되는지 알 수 없다.
            ⚠️ 옆으로 미는 띠가 아니라 <b>줄바꿈</b>이다 — 가로 스크롤 상자는 끝까지 민
            제스처가 페이지로 이어진다(CLAUDE.md).
          */}
          {fresh && (
            <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0">
              {EXAMPLES.map((example) => (
                <li key={example}>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void ask(example)}
                    className="press border-line bg-surface text-muted hover:bg-bg disabled:text-hint cursor-pointer rounded-full border px-3 py-1.5 text-[12px] disabled:cursor-not-allowed"
                  >
                    {example}
                  </button>
                </li>
              ))}
            </ul>
          )}

          <form onSubmit={submit} className="flex items-center gap-2">
            <input
              ref={inputRef}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              maxLength={200}
              placeholder={
                cooldown > 0 ? `${cooldown}초 뒤에 다시 물어볼 수 있어요` : '메시지를 입력하세요'
              }
              aria-label="여행지 질문"
              /*
                회백 바탕 위라 <b>흰 칸</b>이다. 예전에는 fill(회백보다 한 톤 진한 회색)이라
                바탕과 거의 붙어, 쓰는 자리가 아니라 눌린 자국처럼 보였다.
              */
              className="bg-surface border-line text-fg placeholder:text-hint focus-visible:border-brand-deep h-10 min-w-0 flex-1 rounded-full border px-4 text-[13.5px] transition-colors"
            />
            {/*
              동그란 보내기 버튼. 글자 대신 화살표를 쓰는 것도 메신저의 문법이라
              "물어보기"라고 적어 둘 이유가 없다 — 대신 aria-label로 이름을 남긴다.
            */}
            <button
              type="submit"
              disabled={busy || question.trim().length === 0}
              aria-label={asking ? '답을 찾는 중' : '보내기'}
              className="press bg-brand hover:bg-brand-hover text-fg disabled:bg-line disabled:text-hint grid h-10 w-10 flex-none cursor-pointer place-items-center rounded-full disabled:cursor-not-allowed"
            >
              <SendIcon />
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}

function Header({ basis }: { basis: string }) {
  return (
    <div className="flex flex-col gap-0.75 px-1">
      <h2 className="text-fg m-0 text-[18px] font-bold tracking-[-0.02em] lg:text-[17px] lg:tracking-[-0.015em]">
        어디로 갈지 물어보세요
      </h2>
      {/*
        ⚠️ "지금"이 아니라 <b>서버가 준 기간</b>이다("앞으로 30일"). 공사 자료는 실시간이
        아니라 예측·통계값이라 시점을 잘못 말하면 심사에서 바로 지적받는다(CLAUDE.md 절대 규칙).
        화면이 기간을 들고 있지 않은 이유는 창이 실제로 24일에서 30일로 늘어난 적이 있어서다.
      */}
      <span className="text-hint text-[12.5px]">{basis} 예측을 기준으로 찾아드려요</span>
    </div>
  )
}

interface BotRowProps {
  /** 연속된 봇 발언의 첫 줄인가. 프로필과 이름은 첫 줄에만 선다 */
  head: boolean
  /** 마지막 줄인가. 시각은 마지막 줄에만 붙는다 */
  tail: boolean
  at?: string
  children: ReactNode
}

/**
 * 왼쪽(상대) 줄 — 프로필 · 이름 · 말풍선 · 시각.
 *
 * <p>프로필 자리는 <b>첫 줄이 아니어도 비워 둔다.</b> 폭까지 없애면 이어지는 말풍선이
 * 왼쪽으로 밀려 한 사람의 말이 두 줄로 갈라져 보인다.
 */
function BotRow({ head, tail, at, children }: BotRowProps) {
  return (
    /*
     * ⚠️ 오른쪽 여백을 <b>비워 두지 않는다.</b> pr-5로 20px을 늘 남겨 두었더니, 좁은 칸에서
     * 한 문장이 <b>네 줄로 쪼개졌다</b> — 프로필 32px + 사이 8px에 그 20px까지 더해
     * 말풍선이 쓸 수 있는 폭이 60px 가까이 깎였다.
     *
     * <p>시각은 이미 {@code flex-none}이라 <b>필요할 때만</b> 제 폭을 가져간다.
     * 없는 줄까지 미리 자리를 비워 둘 이유가 없었다.
     */
    <div className="chat-in flex items-end gap-2 pr-1">
      <div className="w-8 flex-none self-start">
        {head && (
          /* 프로필은 로고 마크다. 캐릭터를 따로 만들면 정체성 장치가 하나 더 늘어난다 */
          <div className="bg-brand-tint grid h-8 w-8 place-items-center rounded-chip">
            <BrandMark size={20} />
          </div>
        )}
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        {head && <span className="text-hint px-0.5 text-[11px]">PEAKOFF</span>}
        {children}
      </div>
      {tail && at && <time className="text-hint flex-none text-[10px]">{at}</time>}
    </div>
  )
}

interface BubbleProps {
  side: 'bot' | 'user'
  children: ReactNode
}

/**
 * 말풍선.
 *
 * <p>꼬리는 <b>모서리 하나만 각지게</b> 해서 낸다. 삼각형을 덧붙이는 방법도 있지만
 * 그러면 말풍선마다 자리를 맞춰야 하고, 폭이 다른 카드가 끼면 어긋난다.
 */
function Bubble({ side, children }: BubbleProps) {
  return side === 'user' ? (
    <p className="bg-brand text-fg m-0 w-fit rounded-[16px] rounded-tr-[5px] px-3.5 py-2.5 text-[13px] leading-[1.55] break-keep break-words">
      {children}
    </p>
  ) : (
    <p className="bg-surface text-fg shadow-rest m-0 w-fit rounded-[16px] rounded-tl-[5px] px-3.5 py-2.5 text-[13px] leading-[1.55] break-keep break-words">
      {children}
    </p>
  )
}

/** 점 하나. 지연을 달리 줘서 셋이 물결처럼 뛴다. */
function Dot({ delay }: { delay: number }) {
  return (
    <span
      className="chat-dot bg-hint block h-1.5 w-1.5 rounded-full"
      style={{ animationDelay: `${delay}ms` }}
    />
  )
}

function SendIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M2.6 7.9 13 3l-4.3 10.2-1.5-4.2-4.6-1.1Z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
    </svg>
  )
}

/** 막대 칸 수. 여덟이면 12.5% 단위라 두 지역의 차이가 한 칸으로 드러난다. */
const CALM_BAR_SEGMENTS = 8

/**
 * 붐비지 않음 비율 막대. 칸만 채우고 글자로 숫자를 적지 않는다.
 *
 * <p>비율은 서버가 준 값이다(한적도 ≥ 35인 관측의 몫). 화면은 경계를 모르고 칸 수만 계산한다.
 *
 * <h3>손을 올리면 비율이 보인다 (2026-09-16, 사용자 결정)</h3>
 * 막대만 있으면 "왜 그 길이인가"를 알 수 없다. 이유를 적는 것이 아니라 <b>그 값 자체</b>를 보인다 —
 * "해당 기간 한적도 보통 이상 63%". 2026-09-17부터 분자/분모(100/160) 대신 <b>서버가 준 비율</b>(calmShare)을 퍼센트로 적는다(사용자 결정) —
 * 장소×날짜 관측 수는 읽는 사람에게 단위가 안 잡혔다. 화면은 반올림만 한다.
 * 쪽지는 막대 <b>위</b>에 뜬다 — 아래에 두면 카드 하단의 "코스 발견하기 →" 줄을 가린다(2026-09-16).
 *
 * <h3>쪽지는 여행 카드의 느낌표({@code HintDot})와 같은 생김새다</h3>
 * 잉크 바탕 · 흰 글자 · 둥근 모서리 · 그림자. 같은 서비스 안에서 "짚으면 뜨는 쪽지"가 두 가지 모양이면
 * 다른 것으로 읽힌다. 짚기(마우스)와 눌러 붙이기(손가락·키보드)를 가르는 것, 바깥 누름·Esc로 닫는 것도 같다.
 *
 * <h3>⚠️ 쪽지를 카드 밖 {@code document.body}에 그린다</h3>
 * 카드는 {@code overflow-hidden}이고 대화창은 세로로 스크롤한다. 그 안에 절대 위치로 두면 쪽지가 카드 가장자리에서
 * 잘렸다(2026-09-16). 그래서 포털로 몸통에 붙이고 막대의 화면 좌표를 재어 {@code fixed}로 놓는다.
 * 스크롤·창 크기 변경 때 다시 잰다 — 대화창이 밀리면 쪽지도 따라간다.
 */
function CalmBar({ share }: { share: number }) {
  const [hovered, setHovered] = useState(false)
  const [pinned, setPinned] = useState(false)
  const open = hovered || pinned
  const rootRef = useRef<HTMLSpanElement | null>(null)
  const id = useId()
  /** 쪽지의 화면 좌표. 열릴 때와 스크롤·크기 변경 때마다 다시 잰다 */
  const [pos, setPos] = useState<{ bottom: number; left?: number; right?: number; maxWidth: number } | null>(null)

  const filled = Math.round((Math.min(Math.max(share, 0), 100) / 100) * CALM_BAR_SEGMENTS)
  const detail = `해당 기간 한적도 보통 이상 ${Math.round(share)}%`
  const label = `그 기간 붐비지 않을 것으로 예측된 날의 비율, ${CALM_BAR_SEGMENTS}칸 중 ${filled}칸${
    detail ? `. ${detail}` : ''
  }`

  useLayoutEffect(() => {
    if (!open || !detail) {
      return
    }
    const EDGE = 12
    const IDEAL = 240
    function measure() {
      const rect = rootRef.current?.getBoundingClientRect()
      if (!rect) {
        return
      }
      const toRight = window.innerWidth - EDGE - rect.left
      const toLeft = rect.right - EDGE
      /*
       * 막대는 카드 오른쪽 끝에 서므로 대개 왼쪽으로 편다. HintDot과 같은 규칙 —
       * 넓은 쪽으로 펴고, 남은 자리까지만 폭을 준다. 화면 밖으로 나가면 페이지가 옆으로 밀린다.
       */
      // 막대 위로 띄운다. bottom으로 놓으면 쪽지 높이를 몰라도 아래 변이 막대 위 6px에 맞는다.
      const bottom = window.innerHeight - rect.top + 6
      const NUDGE = 8 // 조금 왼쪽으로 — 막대 오른쪽 끝에 딱 맞추면 카드 모서리에 붙어 답답하다
      setPos(
        toRight >= IDEAL || toRight >= toLeft
          ? { bottom, left: Math.max(EDGE, rect.left - NUDGE), maxWidth: Math.min(IDEAL, toRight) }
          : { bottom, right: window.innerWidth - rect.right + NUDGE, maxWidth: Math.min(IDEAL, toLeft) },
      )
    }
    measure()
    window.addEventListener('scroll', measure, true)
    window.addEventListener('resize', measure)
    return () => {
      window.removeEventListener('scroll', measure, true)
      window.removeEventListener('resize', measure)
    }
  }, [open, detail])

  useEffect(() => {
    if (!open) {
      return
    }
    function handlePointerDown(event: PointerEvent) {
      if (!rootRef.current?.contains(event.target as Node)) {
        setPinned(false)
        setHovered(false)
      }
    }
    function handleKey(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setPinned(false)
        setHovered(false)
      }
    }
    document.addEventListener('pointerdown', handlePointerDown)
    window.addEventListener('keydown', handleKey)
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown)
      window.removeEventListener('keydown', handleKey)
    }
  }, [open])

  const bar = (
    <span className="flex flex-none items-center gap-[2px]" aria-hidden="true">
      {Array.from({ length: CALM_BAR_SEGMENTS }, (_, i) => (
        <span key={i} className={`h-2 w-1.5 rounded-[1.5px] ${i < filled ? 'bg-brand' : 'bg-line'}`} />
      ))}
    </span>
  )
  if (!detail) {
    return (
      <span role="img" aria-label={label} className="flex flex-none items-center">
        {bar}
      </span>
    )
  }
  return (
    <span ref={rootRef} className="relative inline-flex flex-none items-center">
      <button
        type="button"
        aria-label={label}
        aria-expanded={open}
        aria-describedby={open ? id : undefined}
        onClick={() => setPinned((current) => !current)}
        /* 마우스만 짚기로 연다. 터치는 pointerenter가 눌림과 함께 와서 둘이 겹친다 — HintDot과 같다 */
        onPointerEnter={(event) => {
          if (event.pointerType === 'mouse') {
            setHovered(true)
          }
        }}
        onPointerLeave={(event) => {
          if (event.pointerType === 'mouse') {
            setHovered(false)
          }
        }}
        onFocus={() => setHovered(true)}
        onBlur={() => setHovered(false)}
        className="focus-visible:ring-brand-deep/60 -m-1 flex cursor-pointer items-center rounded-[4px] border-0 bg-transparent p-1 focus-visible:ring-2 focus-visible:outline-none"
      >
        {bar}
      </button>
      {open &&
        pos &&
        createPortal(
          <span
            id={id}
            role="tooltip"
            style={{
              position: 'fixed',
              bottom: `${pos.bottom}px`,
              left: pos.left !== undefined ? `${pos.left}px` : undefined,
              right: pos.right !== undefined ? `${pos.right}px` : undefined,
              maxWidth: `${pos.maxWidth}px`,
            }}
            className="bg-fg shadow-raised pointer-events-none z-50 w-max rounded-[10px] px-2.5 py-1.5 text-[12px] leading-[1.45] font-medium text-white"
          >
            {detail}
          </span>,
          document.body,
        )}
    </span>
  )
}

/**
 * 답 말풍선들.
 *
 * <p>먼저 <b>말 한 마디</b>가 서고 그 아래 지역 카드가 붙는다. 카드만 툭 오면
 * 대화 중에 표가 하나 떨어진 것처럼 보인다.
 */
function AnswerBubbles({ answer }: { answer: ChatAnswer }) {
  /*
   * 예측이 닿지 않는 훗날을 물었다 — "내년 여름에 갈 만한 데".
   *
   * ⚠️ <b>말풍선 둘로 나눈다.</b> 못 한다는 말과 할 수 있는 말은 다른 마디다.
   * 한 덩어리로 붙이면 거절이 길어지고, 나누면 뒷말이 <b>다시 물을 방법</b>으로 읽힌다.
   *
   * ⚠️ <b>잘못이라고 하지 않는다.</b> 여행은 원래 미리 계획하는 것이라, 미리 묻는 것은
   * 옳은 행동이다. 창 밖 날짜로 코스를 짜도 막지 않고 "아직 예측이 나오지 않은 날짜예요"라고만
   * 하는 것과 같은 태도다(CLAUDE.md).
   */
  if (answer.status === 'TOO_FAR') {
    return (
      <>
        <Bubble side="bot">그때는 아직 예측이 나오지 않았어요.</Bubble>
        <Bubble side="bot">
          {`지금은 ${answer.basis}까지 볼 수 있어요. 그 안으로 물어봐 주시면 찾아드릴게요.`}
        </Bubble>
      </>
    )
  }

  /*
   * 여행지를 묻긴 했는데 우리 자료로는 가릴 수 없는 조건만 실렸다 — "여자친구랑 가기 좋은 곳" ·
   * "화장실 많은 여행지" · "경주 어때?" (2026-09-20, 사용자 결정).
   *
   * ⚠️ <b>지역 카드를 내지 않는다.</b> 예전에는 조건을 조용히 무시하고 한적한 지역을 내줬는데,
   * 사용자는 그것을 그 조건에 맞춰 고른 답으로 읽는다. 못 하는 것을 말하고 물을 방법을 알려 준다.
   *
   * ⚠️ 말은 <b>서버가 쓴 그대로</b> 띄운다. 첫 줄이 못 하는 것, 둘째 줄이 물을 방법이라
   * TOO_FAR와 같은 이유로 말풍선 둘로 나눈다 — 뒷말이 거절의 꼬리가 아니라 다음 걸음으로 읽힌다.
   */
  if (answer.status === 'UNSUPPORTED' && answer.notice) {
    return (
      <>
        {answer.notice.split('\n').map((line) => (
          <Bubble key={line} side="bot">
            {line}
          </Bubble>
        ))}
      </>
    )
  }

  if (answer.status !== 'OK' || answer.cards.length === 0) {
    /*
     * 여행지를 고르는 질문이 아니거나(OFF_TOPIC), 챗봇이 답할 수 없는 상태다.
     * ⚠️ <b>혼내지 않는다.</b> 무엇을 물으면 되는지만 알려주고 물러난다.
     */
    return (
      <Bubble side="bot">
        {answer.status === 'OFF_TOPIC'
          ? '여행지를 고르는 질문에 답할 수 있어요. "한적한 바다 여행지 없나요?"처럼 물어보세요.'
          : '지금은 답을 찾지 못했어요. 잠시 후 다시 시도해 주세요.'}
      </Bubble>
    )
  }

  return (
    <>
      {/*
        관심사나 기간은 읽혀 카드로 답하지만, 가릴 수 없는 조건도 함께 실려 있었다("여자친구랑 다음 주말 바다").
        그 조건은 빠졌다는 것을 <b>카드보다 먼저</b> 말한다 — 말하지 않으면 그것까지 맞춰 고른 답으로 읽힌다.
        서버가 쓴 한 줄이고, 없으면 아무것도 서지 않는다(2026-09-20).
      */}
      {answer.notice && <Bubble side="bot">{answer.notice}</Bubble>}

      {/*
        ■ 기간을 <b>말풍선 안에서</b> 말한다 (2026-09-08)

        잠깐 칩으로 꺼내 카드 위에 세워 봤다가 되돌렸다. 대화창에서 말풍선 밖에 뜬 조각은
        <b>누가 한 말인지가 없어</b> 화면 부속처럼 읽힌다 — 답을 준 것은 봇인데
        그 한 줄만 주인이 없다.

        <p>기간을 문장 앞에 두면 <b>맥락이 먼저</b> 오면서도 여전히 봇이 하는 말이다.
        좁은 기간의 숫자는 요일에 지배당하므로(주말만 보면 열한 곳이 전부 3~22%),
        "한적 15%"를 읽기 전에 <b>그 이틀의 값</b>이라는 것을 알려 두는 일은 그대로 남는다.

        ⚠️ 이것은 <b>절반</b>이다. 좁은 창에서 절대 비율을 그대로 내거는 것이 옳은지는
        아직 정하지 않았다(순위 표현으로 바꾸는 안이 남아 있다).

        ⚠️ 기준(basis)과 관심사(interest)는 <b>서버가 준 말</b>이다. 화면이 "지금"이라고
        지어 말하지 않도록 서버가 함께 내려보내는 값이라, 여기서 문구를 만들어 덮지 않는다.
      */}
      {/*
        ■ 붐비는 기간에는 <b>먼저 그렇다고 말한다</b> (2026-09-08)

        주말처럼 어디나 붐비는 기간에도 카드는 선다 — 그중 나은 곳이 있기 때문이다.
        그런데 그 사실을 말하지 않으면 사용자는 낮은 숫자 둘만 받고 <b>"그럼 어디 가지"</b>로
        남는다. 우리가 아는 것을 말해 주면 <b>날짜를 옮길 수 있다.</b>

        <p>순서가 중요하다. "좋은 곳을 골라봤어요" 뒤에 "어디나 붐벼요"가 오면 앞말을
        뒤집는 꼴이라, <b>사실을 먼저 말하고 그 위에서 골랐다고</b> 잇는다.

        <p>⚠️ <b>말풍선 하나다.</b> 둘로 나눠 봤더니 이어지는 한 마디가 <b>두 번 말한 것</b>처럼
        보였다 — 사람은 이 정도를 한 번에 말한다.
      */}
      <Bubble side="bot">
        {/*
          ■ 붐비는 기간 판단이 바뀌었다 (2026-09-15) — 전 지역 한적 40% 미만 → <b>뽑힌 카드가 모두 붐빔 과반</b>.
          카드에 숫자가 없어서, 추천한 곳이 붐빌 것 같을 때 그 사실을 말할 자리는 이 앞말뿐이다.
          날짜를 옮기라는 말은 쏠림 분산의 핵심 행동이라 빼지 않는다.
        */}
        {answer.crowdedPeriod
          ? `${answer.basis}은 ${
              answer.interest ? `${answer.interest} 여행하기 좋은 곳도` : '골라 본 곳도'
            } 붐비는 날이 많을 것 같아요. 날짜를 옮겨 보면 더 여유로워요.`
          : `${answer.basis} 기준으로 ${
              answer.interest ? `${answer.interest} 여행하기 좋은 곳` : '붐비는 날이 적은 편인 곳'
            }을 골라봤어요.`}
      </Bubble>

      {answer.cards.map((card) => (
        /*
          링크 카드. 메신저의 공유 카드처럼 <b>아래에 버튼이 붙은</b> 형태다 —
          말풍선 안에 링크 글자만 두면 손가락으로 누를 자리가 너무 좁다.
        */
        <article
          key={card.region}
          className="bg-surface shadow-rest w-full overflow-hidden rounded-[16px] rounded-tl-[5px]"
        >
          {/*
            ■ 자료는 뒤에서 돌고, 카드는 결론만 말한다 (2026-09-16, 사용자 결정)

            "한적 20%" 막대(9/15에 걷음), "N월 방문 규모가 작은 편" 줄(9/16에 걷음)처럼 자료 사정을 적던 자리를
            전부 비웠다. 남은 것은 <b>한 문장</b>("바닷가·물가 명소가 많고, 한적한 편이에요")과 이름 옆 막대다.
            문장의 두 절은 각각 서버가 확인한 사실(관심사 몫 중앙값 이상 · 붐비지 않는 관측 과반)에서 온다.
            말할 사실이 없으면 이름만 선다 — 지어낸 줄로 채우지 않는다.
          */}
          <div className="flex flex-col gap-1 p-3">
            {/*
              ■ 이름 옆에 막대 하나 (2026-09-16, 사용자 결정)

              숫자는 여전히 적지 않는다 — "붐비지 않음 75%"는 무엇의 75%인지 읽히지 않는다. 대신 그 기간
              붐비지 않을 것으로 예측된 관측의 몫을 <b>여덟 칸 막대</b>로만 보인다. 두 카드를 나란히 놓으면
              길이 차이가 곧 신호다. 값이 없으면 막대도 없다.

              ⚠️ 글자(▓░)로 그리지 않는다 — 글꼴에 따라 폭이 달라 두 카드의 막대 길이가 어긋난다.
              색은 토큰(bg-brand · bg-line)이고 3단계 혼잡색은 쓰지 않는다 — 이 값은 장소의 등급이 아니라 지역의 비율이다.
            */}
            <div className="flex items-center justify-between gap-3">
              <span className="text-fg text-[14.5px] font-semibold tracking-[-0.01em]">{card.regionName}</span>
              {card.calmShare !== null && (
                <CalmBar share={card.calmShare} />
              )}
            </div>
            {card.line && (
              <p className="text-muted m-0 text-[12.5px] leading-[1.5] break-keep">{card.line}</p>
            )}
          </div>

          {/*
            여기서 기존 흐름으로 넘어간다. 챗봇은 <b>진입점</b>이지 새 흐름이 아니다 —
            지역만 정해 주고 나머지는 이미 있는 코스 만들기가 맡는다.
          */}
          {/*
            ⚠️ 화살표를 <b>글자(→)로 그리지 않는다.</b> 이 저장소의 화살표는 전부
            {@code icons.tsx}의 SVG라, 여기만 유니코드를 쓰면 굵기와 크기가 옆 화면들과
            어긋난다. 글꼴에 따라 모양이 바뀌기도 한다.
          */}
          <Link
            to={`/recommend?region=${card.region}`}
            className="press border-line/70 text-brand-deep hover:bg-bg flex items-center justify-center gap-0.5 border-t px-3 py-2.5 text-[12.5px] font-semibold no-underline"
          >
            이 지역에서 코스 발견하기
            <ChevronRight size={14} />
          </Link>
        </article>
      ))}
    </>
  )
}
