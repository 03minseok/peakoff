import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { CongestionBadge } from '../components/CongestionBadge'
import { CourseMap } from '../components/CourseMap'
import { ListEdgeJump } from '../components/ListEdgeJump'
import { LEVEL_SOLID } from '../components/levelStyles'
import { CARD, CARD_RAISED, PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/styles'
import { DatePicker } from '../components/DatePicker'
import { RegionPicker } from '../components/RegionPicker'
import { isRegionOpen, openRegionOptions, regionNameOf } from '../constants/regions'
import { ApiRequestError, fetchForecastWindow, recommendCourse } from '../services/api'
import { useTrip } from '../state/tripContext'
import type {
  CourseDraft,
  CrowdSensitivity,
  DraftSlot,
  ItineraryDensity,
} from '../types/api'
import {
  formatCompactDate,
  formatDateRange,
  formatKoreanDate,
  formatWeekday,
  today,
} from '../utils/date'
import { withJosa } from '../utils/josa'
import { RELATIVE_BASIS_NOTE } from '../constants/copy'

/**
 * 설문으로 코스를 추천받는 화면.
 *
 * <p>경주를 모르는 사용자의 진입점이다. 나머지 흐름은 "어디를 갈지 이미 아는 사람"만 쓸 수 있다.
 *
 * <p><b>사후 교정이 아니라 사전 분산이다.</b> 붐비는 코스를 짠 뒤 고치라고 하는 대신,
 * 처음부터 덜 붐비는 코스를 쥐여 준다.
 *
 * <h3>왜 결과를 별도 주소로 두지 않는가</h3>
 * 다른 단계는 전부 주소가 따로 있다(/plan → /course → /diagnosis). 그런데 초안은
 * <b>같은 답을 보내도 매번 다른 코스가 온다</b> — 서버가 상위 후보군에서 가중 무작위로 뽑는다.
 * 주소로 다시 열어도 그때 그 코스가 아니므로, 주소를 나눠도 얻는 것이 없다.
 * 대신 "다시 뽑기"를 두어 그 성질을 사용자가 직접 쓸 수 있게 했다.
 *
 * <h3>이 화면에서만 점수를 편다</h3>
 * 초안을 편집 화면으로 넘기면 한적도는 <b>보이지 않는다.</b> 편집 중에 점수를 보여주면
 * "직접 짠 코스"가 아니라 시스템이 유도한 코스가 되어 진단의 의미가 사라진다.
 * 근거를 펴는 자리는 여기 하나뿐이다.
 */

const DURATIONS = [
  { nights: 0, label: '1일' },
  { nights: 1, label: '2일' },
  { nights: 2, label: '3일' },
  { nights: 3, label: '4일' },
]

/*
 * 설문 문항.
 *
 * <b>답이 무슨 값을 뜻하는지는 여기 적지 않는다.</b> "여유(하루 2~3곳)"처럼 숫자를 적으면
 * 서버가 범위를 바꿀 때 화면만 거짓말이 된다. 추천도 반영 비율을 화면에 적지 않는 것과 같은
 * 이유다. 실제로 몇 곳이 담겼는지는 결과 화면이 일자별로 보여준다.
 */
const DENSITY_OPTIONS: { value: ItineraryDensity; label: string }[] = [
  { value: 'RELAXED', label: '여유롭게' },
  { value: 'BALANCED', label: '적당히' },
  { value: 'PACKED', label: '알차게' },
]

const SENSITIVITY_OPTIONS: { value: CrowdSensitivity; label: string; hint: string }[] = [
  { value: 'POPULAR', label: '유명한 곳도 좋아요', hint: '대표 명소를 빼지 않아요' },
  { value: 'MIXED', label: '적당히 섞어주세요', hint: '알려진 곳과 한적한 곳을 함께' },
  { value: 'QUIET', label: '한적한 곳 위주로', hint: '붐빌 것으로 보이는 곳은 빼요' },
]

/* /plan의 선택 버튼과 같은 구조다. 라디오를 sr-only로 숨기고 옆의 span을 버튼처럼 꾸민다.
   sr-only는 화면에서만 감추고 초점은 살려둔다 — display:none이면 키보드로 못 고른다. */
const SEGMENT_BASE =
  'press flex cursor-pointer items-center justify-center rounded-ui px-3 text-center peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand-deep'

/** 한 줄에 나란히 서는 단일 선택 (밀도·기간) */
/*
 * 지역 칸. <b>브랜드색으로 고른 것을 표시한다</b> — 아래 답들(잉크색)과 색을 갈라
 * "어디"와 "어떻게"가 다른 층위임을 눈으로 알린다. 코스 짜기 화면과 같은 규칙이다.
 */

const SEGMENT = `${SEGMENT_BASE} h-11 border border-line bg-surface text-[15px] font-medium text-muted peer-checked:border-fg peer-checked:bg-fg peer-checked:font-semibold peer-checked:text-white`

/**
 * 설명이 함께 붙는 세로 선택 (혼잡 민감도).
 *
 * 한 줄짜리 선택과 달리 <b>브랜드색으로 꽉 채우지 않는다.</b> 밝은 틸 위에서는
 * 둘째 줄의 옅은 설명 글자가 3.5:1까지 떨어져 읽히지 않는다.
 * 옅은 배경(tint)에 진한 테두리(brand-deep)로 선택을 표시해 대비를 지킨다.
 */
const STACKED = `${SEGMENT_BASE} min-h-14 flex-col items-start justify-center gap-0.5 py-2 text-left border border-line bg-surface peer-checked:border-brand-deep peer-checked:bg-brand-tint`

const CARD_TITLE = 'text-fg text-sm font-semibold'

/** 설문 답. 서버에 그대로 실어 보내는 모양이다 */
interface Answers {
  density: ItineraryDensity
  sensitivity: CrowdSensitivity
}

type Phase =
  | { phase: 'survey' }
  | { phase: 'loading' }
  /**
   * 결과가 <b>자기 지역을 들고 다닌다.</b>
   *
   * <p>지역을 무작위로 뽑는 길이 생기면서, 화면 위쪽 폼의 {@code region} 상태와
   * "이 초안이 어느 지역 것인가"가 갈렸다. 뽑은 값을 폼 상태에 써 넣으면
   * 답을 고치러 돌아갔을 때 <b>고른 적 없는 지역이 칸에 적혀 있게</b> 된다.
   * 결과에 함께 실어 두면 폼은 사용자가 고른 것만 들고, 결과는 자기 근거를 들고 선다.
   */
  | { phase: 'result'; draft: CourseDraft; region: string }
  | { phase: 'error'; message: string }

/**
 * 지원 지역 중 하나를 <b>고르게</b> 뽑는다.
 *
 * <p>⚠️ <b>한적한 지역에 가중치를 주지 않는다.</b> 한적한 쪽으로 확률을 기울이면
 * "아무 데나"를 고른 사람들이 늘 같은 두세 곳으로 몰려, 우리가 미는 지역이
 * <b>새로운 혼잡지</b>가 된다 — 이 서비스가 막으려는 2차 오버투어리즘 그 자체다.
 * 홈의 "이번 주 한적한 곳"이 후보를 넓힌 뒤 균등으로 뽑는 것과 같은 규칙이다.
 *
 * <p>한적한 곳으로 보내는 일은 <b>지역 안에서</b> 이미 일어난다. 서버가 그 지역의
 * 상위 후보군에서 가중 무작위로 슬롯을 채우므로, 지역까지 기울일 이유가 없다.
 *
 * <p>목록은 서버가 준 것을 그대로 쓴다({@code openRegionOptions}). 화면에 슬러그를 박아 두면
 * 지역이 늘어도 뽑기에서만 빠진다. <b>준비 중인 지역은 뽑지 않는다</b> — 자료가 없는 지역으로
 * 초안을 만들면 서버가 후보를 못 찾아 "아무 데나"가 오류로 끝난다.
 */
function drawRegion(): string {
  const options = openRegionOptions()
  return options[Math.floor(Math.random() * options.length)]?.slug ?? ''
}

/** 초안 슬롯을 일차별 장소 ID 배열로 접는다. 편집 흐름(TripState.days)이 쓰는 모양이다. */
function toDays(draft: CourseDraft): string[][] {
  const days: string[][] = Array.from({ length: draft.days }, () => [])
  draft.slots.forEach((slot) => {
    // 서버가 후보를 못 채운 일차는 빈 배열로 남는다. 사용자가 편집 화면에서 채우면 된다.
    days[slot.day - 1]?.push(slot.place.id)
  })
  return days
}

export function RecommendPage() {
  const navigate = useNavigate()
  const { restore } = useTrip()

  /*
   * 날짜는 <b>언제나 오늘</b>로 시작한다 (2026-09-01).
   *
   * 예전에는 앞선 코스 짜기의 날짜({@code state.plan?.startDate})를 물려받고, 없으면
   * 일주일 뒤를 채워 두었다. 둘 다 <b>사용자가 이 화면에서 고른 적 없는 날</b>이다 —
   * 특히 물려받은 값은 지난 검색의 흔적이라, 이 문을 다시 열 때마다 남의 답이 먼저 적혀 있다.
   *
   * <p>아래 지역·기간·두 문항과 같은 규칙이다. 미리 채워 둔 답은 사용자가 고른 답과
   * 구분되지 않는다. 날짜만 예외로 비워 둘 수 없으므로(달력 입력은 빈 값이 성립하지 않는다)
   * <b>가장 중립적인 값인 오늘</b>로 두고, 사용자가 직접 옮기게 한다.
   */
  const [startDate, setStartDate] = useState(today)
  /*
   * ⚠️ <b>아무것도 고른 채로 시작하지 않는다</b> (2026-08-31).
   *
   * 기간은 {@code state.plan?.nights ?? 1}이었고 두 문항에는 기본값이 박혀 있었다.
   * 아무것도 안 눌러도 코스를 받을 수 있게 하려던 것인데, <b>켜진 칩은 사용자가 고른 것과
   * 구분되지 않는다</b> — 설문 화면을 열자마자 세 답이 이미 켜져 있으니 그대로 눌러
   * 넘어가게 되고, 자기가 무엇을 골랐는지 모르는 채 결과를 받는다.
   *
   * <p>설문이 이 화면의 <b>전부</b>라 더 그렇다. 문항이 둘뿐인데 둘 다 미리 답해 두면
   * 설문을 두는 의미가 없다.
   */
  const [nights, setNights] = useState<number | null>(null)
  const [answers, setAnswers] = useState<Partial<Answers>>({})
  const [view, setView] = useState<Phase>({ phase: 'survey' })

  /*
   * 지역. 코스 짜기에서 이미 고른 적이 있으면 그 값으로 시작한다.
   *
   * 상수가 아니라 상태인 이유: 이 화면은 코스 짜기를 <b>거치지 않고도</b> 들어올 수 있다.
   * 그 경로로 들어온 사람에게 지역이 고정돼 있으면, 경주를 보러 온 것이 아닌데도
   * 경주 코스를 받게 된다.
   *
   * <p>같은 이유로 <b>기본값도, 물려받은 값도 두지 않는다.</b> 미리 켜 두면 고르지 않은
   * 사람과 경주를 고른 사람이 구분되지 않는다 — 이 문은 어디로 갈지 모르는 사람의 진입점이라
   * 더더욱 대신 정해 주면 안 된다. 코스 짜기에서 고른 지역을 물려받던 것도 걷어냈다
   * (2026-09-01): 지난 검색이 남긴 값이라 <b>이번에 고른 것처럼 보이지만 아무도 고른 적이
   * 없다.</b>
   */
  /*
   * 홈의 챗봇이 고른 지역을 물려받는다(<code>/recommend?region=tongyeong</code>).
   *
   * 챗봇은 <b>진입점</b>이지 새 흐름이 아니다 — 지역만 정해 주고 나머지는 이 화면이 맡는다.
   * 그래서 지역만 채워 두고 날짜·기간·설문은 사용자가 고르게 둔다.
   *
   * ⚠️ <b>처음 한 번만 읽는다.</b> 주소를 계속 지켜보면 사용자가 지역을 바꾼 뒤에도
   * 주소가 그것을 도로 되돌린다.
   */
  const [searchParams] = useSearchParams()
  // 링크로 넘어온 지역이 준비 중이면 칸을 비운 채 시작한다(PlanPage와 같은 이유)
  const [region, setRegion] = useState(() => {
    const requested = searchParams.get('region') ?? ''
    return requested && isRegionOpen(requested) ? requested : ''
  })
  const regionName = regionNameOf(region)
  /*
   * ■ <b>"아무 데나 괜찮아요"</b>. 지역을 우리가 뽑는다.
   *
   * <p>이 화면은 <b>어디로 갈지 모르는 사람의 문</b>인데, 첫 칸이 "어디로 가시나요"라
   * 그 사람이 바로 그 자리에서 막혔다. 열한 곳을 훑어보며 고르는 일 자체가
   * 이미 "어디를 갈지 아는 사람"의 일이다.
   *
   * <p>⚠️ <b>지역과 함께 켜지지 않는다.</b> 둘 다 켜져 있으면 무엇으로 코스를 짰는지
   * 화면이 말할 수 없다. 하나를 고르면 다른 하나가 꺼지므로 <b>잠긴 칸을 만들 필요가
   * 없다</b> — 이 저장소는 "잠긴 버튼은 왜 안 되는지를 설명하지 못한다"를 지킨다.
   *
   * <p>뽑는 시점은 <b>누른 뒤</b>다. 켤 때 미리 뽑아 칸에 적어 두면 사용자가 고른 지역과
   * 구분되지 않고, 무엇보다 "다른 코스도 발견하기"가 같은 지역에 갇힌다.
   */
  const [anyRegion, setAnyRegion] = useState(false)
  const isPastDate = startDate < today()

  /*
   * 예측이 닿는 마지막 날. 코스 짜기와 <b>같은 규칙</b>이다 (2026-09-02에 맞췄다).
   *
   * <p>이 화면에 더 필요한 값이다 — 코스 짜기는 짜 두고 나중에 진단하면 되지만,
   * 여기는 <b>누르는 즉시 초안이 만들어지고</b> 그 초안의 한적도가 예측에서 나온다.
   * 창 밖 날짜를 고르면 점수가 통째로 빈 코스를 받아 들고 "왜 아무 값도 없지"가 된다.
   *
   * <p>실패하거나 목업으로 도는 동안에는 null이고, 그때는 안내를 그리지 않는다.
   * 없는 제약을 설명하는 것보다 조용한 편이 낫다.
   */
  const [forecastEnd, setForecastEnd] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    fetchForecastWindow(controller.signal)
      .then((window) => setForecastEnd(window.lastDate))
      .catch(() => setForecastEnd(null))
    return () => controller.abort()
  }, [])

  /** 고른 날짜가 예측 창 밖인가. <b>막지 않는다</b> — 알리기만 한다 */
  const beyondForecast = forecastEnd !== null && !isPastDate && startDate > forecastEnd
  /*
   * <b>다 골라야 넘어간다.</b> 예전에는 두 문항에 기본값이 있어 지역만 고르면 됐다.
   *
   * <p>지역이 없으면 찾을 범위가 없고, 지난 날짜면 예측이 없어 계산할 것이 없다.
   * 기간과 두 문항은 <b>서버가 실제로 쓰는 값</b>이라(밀도는 슬롯 수를, 민감도는
   * 점수 비중과 하한을 바꾼다) 우리가 대신 정하면 사용자가 고르지 않은 코스가 나온다.
   */
  const canSubmit =
    (Boolean(region) || anyRegion) &&
    nights !== null &&
    answers.density !== undefined &&
    answers.sensitivity !== undefined &&
    !isPastDate

  async function requestDraft() {
    // canSubmit이 이미 걸렀다. 타입만 좁힌다.
    if (nights === null || answers.density === undefined || answers.sensitivity === undefined) {
      return
    }
    /*
     * "아무 데나"면 <b>부를 때마다 다시 뽑는다.</b> 그래서 "다른 코스도 발견하기"가
     * 지역까지 바꾼다 — 아무 데나 괜찮다고 한 사람에게 같은 지역만 되풀이해 보여주면
     * 그 답을 고른 뜻이 사라진다.
     *
     * <p>방금 나온 지역을 빼고 뽑지는 않는다. 가끔 같은 지역이 다시 나오는 편이
     * 균등이고, 그때도 코스는 다르다(서버가 상위 후보군에서 가중 무작위로 뽑는다).
     */
    const target = anyRegion ? drawRegion() : region
    setView({ phase: 'loading' })
    try {
      const draft = await recommendCourse({
        region: target,
        startDate,
        nights,
        density: answers.density,
        sensitivity: answers.sensitivity,
      })
      setView({ phase: 'result', draft, region: target })
    } catch (error) {
      /* 서버 메시지를 그대로 쓴다. "이 지역에서 예상 혼잡을 계산할 수 있는 장소를 찾지
         못했습니다" 같은 문구는 무엇을 바꾸면 되는지까지 알려주므로,
         화면에서 일반 문구로 덮으면 손해다. */
      const message =
        error instanceof ApiRequestError
          ? error.message
          : '코스를 만들지 못했어요.\n잠시 후 다시 시도해 주세요.'
      setView({ phase: 'error', message })
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!canSubmit) {
      return
    }
    void requestDraft()
  }

  /**
   * 초안을 편집 흐름에 올린다. 여기서부터는 사용자의 코스다.
   *
   * <p>지역을 <b>인자로 받는다.</b> 폼의 {@code region}을 쓰면 무작위로 뽑힌 코스가
   * 빈 지역으로 편집 화면에 올라가, 장소를 더 담으려 할 때 검색 범위가 없다.
   */
  function startEditing(draft: CourseDraft, draftRegion: string) {
    /*
     * restore를 쓴다. 원안 기준(baseline)이 null로 초기화되는 것이 중요하다 —
     * 초안을 원안이라고 찍어두면 최종 비교가 "시스템이 짠 코스 대비 개선폭"을 재게 된다.
     * 사용자가 편집을 마치고 진단에 들어가는 순간 그 코스가 원안이 된다.
     */
    /*
     * ⚠️ origin만 'survey'로 남긴다. 원안은 그대로 비운다 — 위 판단은 바뀌지 않는다.
     * 결과 화면이 "바꾼 것이 없다"를 두 갈래로 말하려면 이 여행이 설문에서 왔다는 사실을
     * 어딘가에 남겨야 하는데, 그것을 baseline으로 흉내 내면 개선폭 계산까지 끌려간다.
     * 표식은 표식이고, 원안은 원안이다.
     */
    restore(
      { region: draftRegion, startDate: draft.startDate, nights: draft.nights },
      toDays(draft),
      null,
      'survey',
    )
    navigate('/course')
  }

  if (view.phase === 'result') {
    return (
      <DraftResult
        draft={view.draft}
        regionName={regionNameOf(view.region)}
        onStart={() => startEditing(view.draft, view.region)}
        onReroll={() => void requestDraft()}
        onEditAnswers={() => setView({ phase: 'survey' })}
      />
    )
  }

  return (
    /*
      ■ 넓은 화면에서 /plan과 <b>같은 골격</b>이다 — 왼쪽 설명, 오른쪽 입력

      두 진입점은 홈에서 나란히 선 문이라, 들어간 뒤 화면 구조가 다르면 같은 서비스의
      두 갈래로 읽히지 않는다. 격자(12칸)·비율(5:7)·간격(gap-10)·왼쪽 sticky까지
      /plan과 맞췄다.

      폼을 넓히지 않는 이유도 그쪽과 같다. 입력칸은 넓힌다고 고르기 쉬워지지 않고,
      오히려 라벨과 값 사이를 눈이 멀리 오간다. 남는 왼쪽을 설명으로 채운다.

      좁은 화면에서는 지금까지처럼 설명이 폼 위에 오는 한 줄이다.

      ■ <b>좁은 화면에서는 가운데에 세운다</b> (2026-09-08)

      내용이 화면의 60%에서 끝나고 아래가 통째로 비어 있었다. 위에서부터 쌓이니
      제목만 커 보이고 정작 <b>할 일(입력칸)</b>은 화면 가운데 아래에 걸쳐 있었다.

      ⚠️ {@code min-h}로 두는 것이 핵심이다. {@code h-full}로 잡으면 내용이 화면보다
      길 때 {@code justify-center}가 위아래로 넘쳐 <b>제목이 화면 밖으로 잘린다.</b>
      최소 높이로 두면 내용이 길어지는 순간 남는 공간이 0이 되어 가운데 정렬이
      저절로 꺼진다 — 코스 발견처럼 폼이 긴 화면이 그렇다.

      ⚠️ {@code min-h-full}은 <b>듣지 않는다.</b> 부모(Layout의 main)가 {@code flex-1}로
      늘어난 칸이라 퍼센트 높이가 해석될 기준이 없다. 그래서 화면 높이에서 직접 뺀다 —
      헤더 {@code h-14}(3.5rem)와 본문 아래 여백 {@code pb-8}(2rem)이 그 값이다.

      ⚠️ {@code dvh}가 아니라 {@code svh}다. 주소창이 여닫힐 때마다 높이가 변하면
      가운데가 <b>따라 움직인다</b> — 작은 쪽(주소창이 보이는 상태)으로 고정한다.
    */
    <div className="mx-auto flex min-h-[calc(100svh-5.5rem)] w-full max-w-form flex-col justify-center pb-10 lg:grid lg:min-h-0 lg:max-w-app lg:grid-cols-12 lg:items-start lg:gap-10">
      {/* 폼을 채우는 동안 왼쪽 설명이 따라와 무엇을 하는 화면인지가 계속 남는다 */}
      <section className="flex flex-col gap-3.5 pb-7 lg:sticky lg:top-18 lg:col-span-5 lg:pb-0">
        <h1 className="text-fg m-0 text-[26px] leading-[1.3] font-bold tracking-[-0.025em] lg:text-[36px]">
          어디로 갈지,
          <br />
          같이 발견해볼까요
        </h1>
        {/*
          ⚠️ 글자 크기를 {@code /plan}과 <b>같은 값으로</b> 둔다(제목 26→36, 본문 15.5).
          예전에는 27→34 / 14.5였다. 폼이 가운데 한 줄이던 시절에는 그게 맞았지만,
          좌우 두 칸으로 바꾸면서 두 화면의 제목이 <b>같은 자리에 서게 됐다</b> —
          홈에서 나란히 선 두 문을 지나 들어왔는데 한쪽 제목만 6px 작으면
          한쪽이 곁다리로 읽힌다.

          <h3>⚠️ "오늘의 혼잡도"가 아니라 "그날의 혼잡도"다</h3>
          이 화면은 여행 날짜를 따로 고르게 하고, 코스를 만들 때 보는 것은 <b>그 날짜의
          예측 혼잡도</b>다. 오늘 것이 아니다.

          <p>결과 화면의 "오늘의 경주가 뽑혔어요"는 <b>뽑은 시점</b>을 뜻하므로 그대로 두지만,
          이 문장은 <b>어느 날 데이터를 썼는가</b>에 대한 주장이라 성격이 다르다.
          9월 16일 여행을 만들어 놓고 "오늘의 혼잡도"를 읽으면 화면이 거짓을 말하는 셈이고,
          예측 기반이라는 서비스의 핵심이 그 한 단어에서 무너진다.

          <p>본문은 <b>한 문단 두 줄</b>이다. 문단을 나누면 그 사이 간격만큼 왼쪽이
          길어져 오른쪽 폼과 무게가 어긋난다.

          <p>뒷줄("언제든 바꿀 수 있어요")을 붙여 두는 이유는 이 문이 "정해둔 게 없으니
          맡기겠다"는 사람의 자리라서다 — <b>맡기는 데 따르는 불안을 먼저 덜어야</b>
          답을 고르기 시작한다.

          <p>혼잡 이야기가 이 두 줄에서 빠졌지만 화면에서 사라지지는 않는다 —
          아래 순서도 ②("장소마다 얼마나 붐빌지 함께 보여드려요")와 오른쪽 문항
          ("붐비는 곳은 얼마나 피하고 싶나요?")이 그 자리를 맡는다.
        */}
        <p className="m-0 text-[15.5px] leading-[1.65] text-pretty">
          몇 가지 설문으로 새로운 여행 코스를 찾아드릴게요.
          <br />
          마음에 들지 않는 곳은 언제든 바꿀 수 있어요.
        </p>

        {/*
          반대편 문으로 가는 길. /plan이 이쪽으로 보내는 링크를 갖고 있으므로
          <b>이쪽도 같은 자리에 마주 두어야</b> 두 문이 서로를 가리킨다.
          예전에는 폼 맨 아래에 있어서, 답을 다 채운 뒤에야 "직접 짤 수도 있구나"를 알았다.
        */}
        <Link
          to="/plan"
          className="text-brand-deep -mx-1 w-fit rounded-chip px-1 py-0.5 text-[13.5px] font-semibold no-underline hover:underline"
        >
          가고 싶은 곳이 있다면? 직접 코스 짜기
        </Link>

        {/*
          넓은 화면에서만 편다. 좁은 화면에서는 이 세 줄을 읽느라 정작 입력칸이
          화면 밖으로 밀려난다 — 여기서 할 일은 읽는 것이 아니라 고르는 것이다.
          {@code /plan}과 같은 규칙이다.

          ⚠️ <b>위 본문과 다른 것을 말한다.</b> 본문은 우리가 무엇을 보고 무엇을 주는가이고,
          이 목록은 <b>다음에 벌어지는 순서</b>다. 한때 "답하면 돼요 → 찾아드려요 →
          고칠 수 있어요"였는데 그건 본문을 두 번 적은 것이었다.

          내용은 실제 결과 화면이 하는 일 그대로다 — 코스가 나오고, 장소마다 한적도가
          붙고, 마음에 안 들면 다시 뽑는다("다른 코스도 발견하기").
        */}
        <ol className="mt-3 hidden list-none flex-col gap-4 p-0 lg:flex">
          {[
            '두 문항에 답하면 코스가 나와요',
            '장소마다 얼마나 붐빌지 함께 보여드려요',
            '마음에 들 때까지 다시 찾아봐요',
          ].map((step, index) => (
            <li key={step} className="flex items-center gap-3">
              <span
                className="bg-brand-tint text-brand-deep grid h-7 w-7 flex-none place-items-center rounded-full font-mono text-[13px] font-semibold"
                aria-hidden="true"
              >
                {index + 1}
              </span>
              <span className="text-muted text-[14px] leading-[1.5]">{step}</span>
            </li>
          ))}
        </ol>

        {/*
          지금까지 고른 답. <b>넓은 화면에서만</b> 편다.

          <h3>왜 여기에 두는가</h3>
          이 골격은 {@code /plan}에 맞춰 짰는데, 그쪽 폼은 카드 셋이라 좌우가 비슷한
          높이에서 끝난다. 이 화면의 폼은 카드 넷에 제출까지라 <b>60%쯤 더 길어서</b>,
          왼쪽은 순서도에서 끝나고 오른쪽만 계속 내려갔다 — 붙박이로 세워 둔 왼쪽 칸
          아래로 400px 넘게 빈 채 따라다녔다.

          ⚠️ 빈 자리를 <b>여백 조정으로</b> 메우려던 시도는 되돌렸다(2026-08-30).
          칸을 화면 높이만큼 늘리고 위아래로 벌렸더니, 붙박이 칸이 자기 격자 행 끝에서
          위로 밀려 <b>스크롤할 때 제목이 헤더 밑으로 잘렸다.</b> 붙박이는 자기 행을
          벗어나 머무를 수 없다. 늘리는 대신 <b>담을 것을 둔다.</b>

          <h3>같은 말을 두 번 하는 것이 아니다</h3>
          이 칸이 값을 갖는 순간은 <b>스크롤한 뒤</b>다. 날짜 칸까지 내려가면 지역·템포·
          민감도 카드는 이미 화면 밖이라, 제출 직전에 <b>네 답을 한자리에서 보는 곳이
          여기뿐</b>이다. 폼 바닥의 요약 줄은 지역과 날짜만 말한다.

          <h3>고르는 자리가 아니다</h3>
          누를 수 없는 표시로 둔다. 여기서도 고치게 하면 같은 답을 두 곳에서 고르게 되고,
          어느 쪽이 진짜인지 화면이 스스로 헷갈린다. 고치는 자리는 오른쪽 폼 하나다.
        */}
        {/*
          ⚠️ 흰 면이다. 홈의 카드 안쪽 칸은 회백(bg-bg)으로 눌러 담지만 <b>거기는 흰 카드
          안</b>이라 한 칸 내려가는 것이 경계가 된다. 이 화면의 바탕이 이미 회백이라
          같은 색을 쓰면 <b>칸이 통째로 사라져</b> 네 줄이 허공에 뜬 글자로 보였다.
          오른쪽 문항 카드와 같은 흰 면을 쓰면 "같은 화면의 같은 종류"로 묶인다.
        */}
        <div className={`${CARD} hidden flex-col gap-2.5 px-4 py-3.5 lg:flex`}>
          <span className="text-fg text-[13px] font-bold tracking-[-0.01em]">
            이렇게 찾아볼게요
          </span>
          <dl className="m-0 flex flex-col gap-2">
            {[
              /* 아직 뽑기 전이라 이름을 적을 수 없다. 무엇을 골랐는지만 말한다 */
              { term: '지역', value: anyRegion ? '무작위' : regionName },
              {
                term: '일정',
                value: DENSITY_OPTIONS.find((o) => o.value === answers.density)?.label ?? '',
              },
              {
                term: '혼잡',
                value:
                  SENSITIVITY_OPTIONS.find((o) => o.value === answers.sensitivity)?.label ?? '',
              },
              // 기간을 고르기 전에는 언제까지인지 말할 수 없다. 빈 자리가 그대로 답이다.
              { term: '날짜', value: nights === null ? '' : formatDateRange(startDate, nights) },
            ].map((row) => (
              <div key={row.term} className="flex items-baseline justify-between gap-3">
                <dt className="text-hint m-0 flex-none text-[12.5px]">{row.term}</dt>
                {/*
                  값이 길면(“유명한 곳도 좋아요”) 줄바꿈 대신 오른쪽 끝에서 자른다.
                  두 줄이 되면 네 줄짜리 표의 높이가 답에 따라 들쭉날쭉해진다.
                */}
                <dd className="text-fg m-0 min-w-0 truncate text-[13px] font-semibold">
                  {row.value}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <form className="flex flex-col gap-3.5 lg:col-span-7" onSubmit={handleSubmit}>
        {/*
          지역이 맨 앞에 오는 이유: 뒤의 답들이 전부 <b>그 지역 안에서</b> 어떻게 다닐지다.
          "한적한 곳 위주로"를 고른 뒤에 지역을 바꾸면 앞의 답을 다시 읽어야 한다.
          코스 짜기 화면도 지역을 첫 칸에 두고 있어 두 화면의 순서가 맞는다.
        */}
        <fieldset className={`${CARD_RAISED} m-0 flex flex-col gap-3.5 border-0 p-4.5`}>
          {/*
            legend를 div로 한 겹 감싼다.

            감싸지 않으면 브라우저가 legend를 <b>fieldset 테두리 위로 끌어올려</b> 특별하게 배치한다.
            테두리를 지운 카드에서는 그 자리가 카드 <b>바깥</b>이 되어, 제목만 상자 위로 튀어나온다.
            다른 카드들과 같은 규칙이다 — 하나만 빼먹으면 그 카드의 제목만 위치가 다르다.
          */}
          <div>
            <legend className={`${CARD_TITLE} p-0`}>어디로 가시나요</legend>
          </div>
          {/*
            코스 짜기와 같은 컴포넌트다. RegionPicker 주석 참고.

            지역을 고르면 "아무 데나"가 꺼진다. 둘을 <b>서로 끄게</b> 두면 잠긴 칸도,
            "지역을 지우고 다시 고르세요" 같은 안내도 필요 없다.
          */}
          <RegionPicker
            value={region}
            onChange={(slug) => {
              setRegion(slug)
              setAnyRegion(false)
            }}
          />
          {/*
            <b>어디로 갈지 모르는 사람의 자리.</b> 이 화면이 그 사람의 문인데 첫 칸이
            "어디로 가시나요"라 거기서 막혔다.

            <p>체크박스를 label로 감싸 글자를 눌러도 켜지게 한다 — 네모 하나만 누르게 하면
            손가락으로는 잘 안 맞는다(저장 시트의 공개 토글과 같은 모양).

            <p>⚠️ <b>지원 지역 수를 문구에 적지 않는다.</b> 목록의 원천은 서버이고,
            지역이 늘면 이 문장만 옛 수로 남는다.
          */}
          <label className="hover:bg-bg -mx-1.5 flex cursor-pointer items-start gap-2.5 rounded-[12px] px-1.5 py-2 transition-colors">
            <input
              type="checkbox"
              checked={anyRegion}
              onChange={(event) => {
                setAnyRegion(event.target.checked)
                /* 켜는 순간 고른 지역을 비운다. 남겨두면 무엇으로 짰는지가 흐려진다 */
                if (event.target.checked) {
                  setRegion('')
                }
              }}
              className="accent-brand mt-0.5 h-4 w-4 flex-none cursor-pointer"
            />
            <span className="flex flex-col gap-0.5">
              <span className="text-fg text-[13.5px] font-medium">아무 데나 괜찮아요</span>
              <span className="text-hint text-[12px] leading-[1.55]">
                갈 만한 지역 중 한 곳을 무작위로 골라 드려요.
              </span>
            </span>
          </label>
        </fieldset>

        {/*
          "어떤 곳을 좋아하세요"(여행 스타일)를 2026-08-27에 걷어냈다.

          역사·자연·문화 셋 중 고르게 했는데, 하나만 고르면 후보가 통째로 쪼그라들었다 —
          제주시에서 역사만 고르면 3곳, 서귀포는 2곳이다. 네댓 칸을 채워야 하는 코스가
          거기서 이미 막혔다.

          지금은 서버가 코스에 어울리지 않는 것만 빼고(음식점·숙박·축제·리조트) 나머지에서
          가중 무작위로 뽑는다. 남은 세 문항은 전부 "어떻게 다닐지"를 묻는 것이라
          화면의 성격도 한 갈래로 모였다.
        */}
        <fieldset className={`${CARD_RAISED} m-0 flex flex-col gap-3 border-0 p-4.5`}>
          {/*
            legend를 div로 감싼다. 감싸지 않으면 브라우저가 legend를 fieldset 테두리 위로
            끌어올려 배치해서, border-0인 카드에서는 제목만 박스 밖으로 삐져나온다.
          */}
          <div>
            <legend className={`${CARD_TITLE} p-0`}>오늘은 어떤 템포로 떠나볼까요?</legend>
          </div>
          <div className="grid grid-cols-3 gap-2">
            {DENSITY_OPTIONS.map((option) => (
              <label key={option.value}>
                <input
                  type="radio"
                  name="density"
                  className="peer sr-only"
                  checked={answers.density === option.value}
                  onChange={() => setAnswers((prev) => ({ ...prev, density: option.value }))}
                />
                <span className={SEGMENT}>{option.label}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className={`${CARD_RAISED} m-0 flex flex-col gap-3 border-0 p-4.5`}>
          {/*
            legend를 div로 감싼다. 감싸지 않으면 브라우저가 legend를 fieldset 테두리 위로
            끌어올려 배치해서, border-0인 카드에서는 제목만 박스 밖으로 삐져나온다.
          */}
          <div>
            <legend className={`${CARD_TITLE} p-0`}>붐비는 곳은 얼마나 피하고 싶나요?</legend>
          </div>
          <div className="flex flex-col gap-2">
            {SENSITIVITY_OPTIONS.map((option) => (
              <label key={option.value}>
                <input
                  type="radio"
                  name="sensitivity"
                  className="peer sr-only"
                  checked={answers.sensitivity === option.value}
                  onChange={() => setAnswers((prev) => ({ ...prev, sensitivity: option.value }))}
                />
                <span className={STACKED}>
                  <span className="text-fg text-[14.5px] font-semibold">{option.label}</span>
                  <span className="text-hint text-[11.5px]">{option.hint}</span>
                </span>
              </label>
            ))}
          </div>
          {/*
            서비스가 무엇을 하는 곳인지 밝히는 한 줄이다. "유명한 곳도 좋아요"를 골라도
            붐비는 곳만으로 채워지지 않는데, 말해두지 않으면 고장으로 읽힌다.
          */}
          <p className="text-hint m-0 text-[12px] leading-[1.6]">
            어떤 답을 골라도 붐빌 것으로 예측되는 곳만으로 채우지는 않아요.
          </p>
        </fieldset>

        {/*
          "어떻게 이동하세요"(자차/대중교통)를 2026-08-27에 걷어냈다.

          이 답이 후보 반경을 정했는데, 대중교통(8km)을 고르면 후보가 다시 크게 잘렸다 —
          여행 스타일과 같은 증상이다. 거리 제한은 남기되 넉넉한 쪽 하나로 고정했다
          (CourseDraftService.DAY_RADIUS_KM).

          설문에서 무언가를 고르게 하려면 어느 답을 골라도 코스가 나와야 한다.
          고른 대가로 결과가 비는 문항은 선택지가 아니라 함정이다.
        */}
        <fieldset className={`${CARD_RAISED} m-0 flex flex-col gap-3 border-0 p-4.5`}>
          {/*
            legend를 div로 감싼다. 감싸지 않으면 브라우저가 legend를 fieldset 테두리 위로
            끌어올려 배치해서, border-0인 카드에서는 제목만 박스 밖으로 삐져나온다.
          */}
          <div>
            <legend className={`${CARD_TITLE} p-0`}>언제 며칠 가세요</legend>
          </div>
          {/* 코스 짜기와 같은 컴포넌트다. DatePicker 주석 참고 */}
          <DatePicker
            value={startDate}
            onChange={setStartDate}
            forecastEnd={forecastEnd}
            ariaLabel="여행 시작일"
          />
          <div className="grid grid-cols-4 gap-2">
            {DURATIONS.map((option) => (
              <label key={option.nights}>
                <input
                  type="radio"
                  name="nights"
                  className="peer sr-only"
                  checked={nights === option.nights}
                  onChange={() => setNights(option.nights)}
                />
                <span className={SEGMENT}>{option.label}</span>
              </label>
            ))}
          </div>
          {isPastDate && (
            <p className="text-crowded-deep m-0 text-[12.5px]">오늘 이후 날짜를 골라주세요.</p>
          )}

          {/*
            예측 창 밖이라고 <b>막지 않는다.</b> 색도 경고(붐빔)가 아니라 보통(앰버)이다 —
            무언가 잘못됐다는 뜻이 아니라 "지금은 아직"이라는 뜻이라서다.
            코스 짜기의 같은 안내와 문장까지 맞춘다.
          */}
          {beyondForecast && (
            <div className="bg-moderate-tint rounded-ui flex items-start gap-2.5 px-3.5 py-3">
              <span
                className="bg-moderate mt-1.5 h-2 w-2 flex-none rounded-full"
                aria-hidden="true"
              />
              <p className="text-moderate-deep m-0 text-[12.5px] leading-[1.6]">
                예상 혼잡은{' '}
                <strong className="font-semibold">{formatKoreanDate(forecastEnd!)}</strong>까지만
                나와 있어요.
                <br />
                이 날짜로도 코스를 받을 수 있지만 한적도는 비어 나와요 — 여행이 가까워지면
                다시 진단할 수 있어요.
              </p>
            </div>
          )}
        </fieldset>

        {view.phase === 'error' && (
          <p className="bg-crowded-tint text-crowded-deep rounded-ui m-0 px-4 py-3 text-[13px] leading-[1.6] whitespace-pre-line">
            {view.message}
          </p>
        )}

        <div className="mt-2 pb-4">
          <div className="flex items-center justify-between px-1 pb-2.5">
            <span className="text-[13px]">{anyRegion ? '지역 무작위' : regionName}</span>
            {/* 위 요약표와 같은 규칙 — 고르지 않은 기간의 날짜 범위는 적지 않는다 */}
            <span className="text-fg font-mono text-[13px] font-medium">
              {nights === null ? '' : formatDateRange(startDate, nights)}
            </span>
          </div>
          {/*
            ⚠️ <b>"오늘의"를 뗐다.</b> 이 화면은 바로 위에서 날짜를 고르게 하고 예측 창이
            앞으로 24~30일이라 대부분 미래 날짜다 — 고른 날짜가 화면 오른쪽에 적혀 있는데
            버튼만 오늘이라고 말하고 있었다. 홈 카드에서 같은 말을 걷어낸 것과 같은 이유다
            (HomePage "새로운 여행을 발견할래요" 옆 주석).

            <b>"여행"이 아니라 "코스"다.</b> 이 버튼이 내놓는 것은 여행 한 벌이 아니라
            <b>코스 초안</b>이고, 그 뒤 편집·진단·교체가 남아 있다. 다른 화면에서 이 문으로
            들어오는 링크도 "코스 발견하기"라 이름이 문 앞뒤로 같아야 같은 문으로 읽힌다
            (마이페이지 빈 화면).
          */}
          <button type="submit" className={PRIMARY_BUTTON} disabled={!canSubmit || view.phase === 'loading'}>
            {view.phase === 'loading' ? '코스를 짜는 중…' : '코스 발견하기'}
          </button>
          {/*
            "직접 짤래요"는 <b>왼쪽 설명으로 옮겼다.</b> /plan이 반대편 링크를 그 자리에
            두고 있어 두 화면이 마주 보게 된다. 여기 두면 답을 다 채운 뒤에야
            다른 길이 있다는 것을 알게 된다.

            좁은 화면에서는 왼쪽 설명이 폼 위에 오므로 그때도 먼저 보인다.
          */}
        </div>
      </form>
    </div>
  )
}

interface ResultProps {
  draft: CourseDraft
  regionName: string
  onStart: () => void
  onReroll: () => void
  onEditAnswers: () => void
}

/**
 * 초안 미리보기.
 *
 * <p>슬롯마다 <b>왜 이곳인지</b>를 편다. 근거 없는 추천을 만들지 않는다는 원칙이
 * 화면에서 지켜지는 자리이고, 데이터 활용을 증명하는 장치이기도 하다.
 */
function DraftResult({ draft, regionName, onStart, onReroll, onEditAnswers }: ResultProps) {
  // 일차별로 끊어 그린다. 서버가 일차·순서대로 내려주므로 다시 정렬하지 않는다.
  const dayNumbers = Array.from({ length: draft.days }, (_, index) => index + 1)

  /*
    지도에 넘길 것들. 같은 곳이 여러 날에 담길 수 있어 <b>id로 한 번 걸러</b> 넘긴다 —
    마커가 겹쳐 쌓이면 지도에서 한 곳이 여러 번 찍힌 것처럼 보인다.
  */

  /**
   * 지도에 어느 일차를 그릴지. 'all'이면 전체를 한 번에.
   *
   * <p>진단·결과 화면과 <b>같은 장치</b>다. 여러 날을 겹쳐 두면 선이 서로를 가로질러
   * "어느 날 어디를 도는지"가 오히려 안 보인다.
   *
   * <h3>기본값은 1일차다</h3>
   * 전체로 열면 첫 화면이 <b>선 여럿이 뒤엉킨 그림</b>이라, 정작 알고 싶은
   * "첫날 어디부터 도나"가 안 보인다. 아래 목록도 1일차부터 시작하므로
   * 지도와 목록이 같은 날을 가리킨 채로 화면이 열린다.
   *
   * <p>진단 화면도 1일차로 연다({@code DiagnosisPage.mapDay}). 전체는 하루하루를
   * 본 뒤 합쳐 보는 자리라 탭 끝에 두고, 열자마자 보여줄 것은 아니다.
   */
  const [mapDay, setMapDay] = useState<number | 'all'>(1)

  /* 일차별 방문 순서. 배열이 여럿이면 CourseMap이 마커를 "2-1"처럼 매긴다 */
  const allRoutes = useMemo(
    () =>
      Array.from({ length: draft.days }, (_, index) =>
        draft.slots
          .filter((slot) => slot.day === index + 1)
          .sort((a, b) => a.order - b.order)
          .map((slot) => slot.place.id),
      ),
    [draft.slots, draft.days],
  )

  /*
    고른 일차만 넘긴다. 배열이 하나면 CourseMap이 마커를 "1, 2, 3"으로 매기고,
    여럿이면 "2-1"처럼 일차를 붙인다 — 여기서 걸러 넘기는 것만으로 번호 표기가
    그 날 기준으로 바뀐다.
  */
  const mapRoutes = useMemo(
    () => (mapDay === 'all' ? allRoutes : [allRoutes[mapDay - 1] ?? []]),
    [allRoutes, mapDay],
  )

  /*
    지도에 올릴 장소. <b>보이는 경로에 든 것만</b> 넘긴다 — 다른 날 장소까지 두면
    회색 점이 흩뿌려져 "이 날 어디를 도는지"가 오히려 안 보인다.

    같은 곳이 여러 날에 담길 수 있어 id로 한 번 거른다. 마커가 겹쳐 쌓이면
    지도에서 한 곳이 여러 번 찍힌 것처럼 보인다.
  */
  const mapPlaces = useMemo(() => {
    const ids = new Set(mapRoutes.flat())
    const seen = new Set<string>()
    return draft.slots
      .map((slot) => slot.place)
      .filter((place) => ids.has(place.id))
      .filter((place) => (seen.has(place.id) ? false : (seen.add(place.id), true)))
  }, [draft.slots, mapRoutes])

  const mapLevels = useMemo(
    () => Object.fromEntries(draft.slots.map((slot) => [slot.place.id, slot.level])),
    [draft.slots],
  )

  return (
    <div className="mx-auto flex w-full max-w-read flex-col gap-3.5 pb-10">
      {/*
        같은 답을 보내도 매번 다른 코스가 온다. 그 우연을 <b>여기서만 드러낸다.</b>
        숨기면 "왜 아까랑 다르지?" 하고 혼란스러워하므로 드러내는 편이 정직하고,
        기능 성격상으로도 "정해둔 게 없으니 맡기겠다"는 사용자의 자리다.

        <h3>⚠️ 선이 있다 — "운으로 뽑았다"가 아니라 "운이 섞였다"</h3>
        <pre>
        허용   "오늘의 경주가 뽑혔어요"  "매번 다른 코스가 나와요"
        금지   "완전히 랜덤으로 골랐어요"  "운에 맡기세요"
        </pre>
        앞은 <b>결과가 다양하다</b>는 말이고 뒤는 <b>기준이 없다</b>는 말이다. 우리는 취향
        (밀도·민감도)과 한적도로 후보를 거른 뒤 그 안에서 뽑으므로, 우연을 말하되
        기준이 있다는 것이 함께 읽혀야 한다.

        <p><b>제목이 앞 화면의 약속을 그대로 이행한다.</b> 설문 화면이 "몇 가지 설문으로
        <b>새로운</b> 여행 코스를 찾아드릴게요"라고 했고, 여기서 "<b>새로운</b> 경주를
        발견했어요"라고 받는다. <b>같은 낱말이 두 화면을 잇는 것이 요점이다</b> —
        한쪽만 다른 말로 바꾸면 약속과 이행이 서로를 가리키지 않는다.

        <p>둘째 줄이 <b>근거</b>다("취향은 챙기고, 붐빔은 살짝 비켜간"). 제목이 무엇을
        받았는지 말하고 부제가 어떻게 골랐는지 말한다. <b>둘째 줄을 지우지 말 것</b> —
        지우면 "발견"이 어디서 왔는지가 사라진다.

        <p>매번 다르다는 것은 제목이 지지 않아도 된다. 아래 "다른 코스도 발견하기"
        버튼이 <b>이게 전부가 아니다</b>를 이미 말한다.

        <p>⚠️ 한때 "오늘의 경주가 뽑혔어요!"였다. <b>오늘이 아니다</b> — 여행 날짜는
        사용자가 따로 고르고 대개 미래 날짜다. 홈에는 진짜 "오늘의 경주"(오늘의 혼잡)가
        따로 있어, 한 서비스에서 같은 말이 두 뜻으로 쓰이게 된다.

        <p>⚠️ <b>대안 시트(장소 교체)에는 이 말투를 쓰지 않는다.</b> 그쪽은 사용자가 이미
        고른 곳을 대신할 것을 찾는 자리라 "이걸 왜 추천했나"에 답이 있어야 하고, 바로 아래
        추천도와 반영 비율을 편다. 거기서 운을 강조하면 그 숫자가 구색이 된다.

        <p>⚠️ <b>조사를 글자로 박지 않는다.</b> 지역이 셋이던 때는 모두 모음으로 끝나
        (경주·제주시·서귀포시) "를"이었지만, 지금은 통영·남원·태안·춘천·가평이 있어
        <b>"통영를 발견했어요"</b>가 된다. 지역을 무작위로 뽑는 길이 생기면서
        절반 가까이가 그 쪽으로 나온다. 받침 판별은 {@code withJosa}에 맡긴다.
      */}
      <header className="flex flex-col gap-2">
        {/*
          ■ 기능 이름을 세운다 — 진단 화면의 TIME OFF·PLACE OFF와 같은 모양

          FULL PEAKOFF는 <b>브랜드명(PEAK OFF)과 이어져 있어</b> 헤더 로고가 뜻을 받쳐 준다.
          "PEAK OFF를 통째로"로 읽히므로 처음 보는 사람도 기댈 데가 있고,
          세 이름이 한 가족으로 선다 — 날짜는 TIME OFF, 장소는 PLACE OFF, 코스 전체는 여기.

          ⚠️ "오늘의 코스"였다가 고쳤다. <b>오늘이 아니다</b> — 여행 날짜는 사용자가 따로
          고르고, 예측 창이 앞으로 24~29일이라 대개 미래 날짜다. 알약(pill) 모양도
          걷어냈다. 진단 화면의 두 이름과 같은 자리에 서는 말이라 모양도 같아야 한다.

          ⚠️ <b>홈에는 붙이지 않는다.</b> 처음 온 사람이 서는 자리라 내부 용어를 두면
          진입 문턱만 올라간다.
        */}
        <span className="text-brand-deep text-[12px] font-semibold tracking-[0.04em]">
          FULL PEAKOFF
        </span>
        <h1 className="text-fg m-0 text-[26px] leading-[1.3] font-bold tracking-[-0.025em]">
          새로운 {withJosa(regionName, '을/를')} 발견했어요
        </h1>
        <p className="text-muted m-0 text-[14px] leading-[1.6] text-pretty">
          취향은 챙기고, 붐빔은 살짝 비켜간 코스예요.
        </p>
      </header>

      {/* 코스 총점. 슬롯 한적도의 평균이고 추천도가 섞이지 않는다 */}
      <section className={`${CARD_RAISED} flex items-center justify-between gap-3 p-4.5`}>
        <div className="flex flex-col gap-1">
          <span className="text-hint text-[12px]">코스 전체 한적 지수</span>
          <div className="flex items-baseline gap-2">
            <span className="text-fg font-mono text-[30px] leading-none font-semibold">
              {draft.totalQuietness}
            </span>
            <CongestionBadge
              level={draft.totalLevel}
              label={draft.totalLevelLabel}
              size="sm"
            />
          </div>
        </div>
        <div className="flex flex-col items-end gap-1">
          <span className="text-fg font-mono text-[13px] font-medium">
            {formatDateRange(draft.startDate, draft.nights)}
          </span>
          <span className="text-hint text-[12px]">{draft.slots.length}곳</span>
        </div>
      </section>
      {/* 배지가 무엇을 기준으로 한 말인지 — 문장은 constants/copy 한 곳에만 있다 */}
      <p className="text-hint m-0 -mt-1 px-1 text-[12px] leading-[1.5] text-pretty">
        {RELATIVE_BASIS_NOTE}
      </p>

      {/*
        ■ 코스를 지도로 편다

        목록만으로는 <b>얼마나 흩어져 있는지</b>가 안 보인다. 설문으로 받은 코스는
        사용자가 고른 곳이 아니라서 "이게 다닐 만한 동선인가"가 첫 질문인데,
        그 답은 줄글이 아니라 지도가 한다.

        진단·결과 화면과 <b>같은 컴포넌트</b>를 쓴다. 마커 번호 매기기(여러 날이면
        "2-1"), 등급 색, 지도 키가 없을 때의 대체 화면이 이미 그 안에 있다 —
        화면마다 따로 그리면 같은 코스가 화면마다 달리 보인다.

        ⚠️ {@code useMemo}가 필수다. 매 렌더 새 배열을 만들면 CourseMap의 다시 그리기
        effect가 값이 그대로인데도 매번 돌아 마커를 지웠다 다시 만든다.
      */}
      <section className={`${CARD_RAISED} flex flex-col gap-3 p-4.5`}>
        <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-2">
          <h2 className="text-fg m-0 text-[15px] font-semibold">코스 지도</h2>

          {/*
            하루짜리 일정에는 고를 것이 없다. 탭이 하나뿐이면 누를 수 있다는 신호만 주고
            아무것도 바뀌지 않아 오히려 헷갈린다.

            <b>일차가 먼저, 전체가 마지막이다.</b> 탭은 왼쪽부터 읽히는데 "전체"를 앞에 두면
            Day 1이 첫 칸이 아니어서 아래 목록의 순서와 어긋난다. 결과 화면과 같은 규칙이다.
          */}
          {draft.days > 1 && (
            <div className="flex gap-1.5" role="group" aria-label="지도에 표시할 일차">
              {([...allRoutes.map((_, index) => index + 1), 'all'] as const).map((tab) => {
                const active = tab === mapDay
                return (
                  <button
                    key={tab}
                    type="button"
                    className={`rounded-chip h-8 cursor-pointer px-3 text-[12.5px] font-semibold whitespace-nowrap press ${
                      active ? 'bg-fg text-white' : 'bg-bg text-hint hover:text-fg'
                    }`}
                    aria-pressed={active}
                    onClick={() => setMapDay(tab)}
                  >
                    {tab === 'all' ? '전체' : `Day ${tab}`}
                  </button>
                )
              })}
            </div>
          )}

          {/* 마커 번호 규칙은 여러 날을 겹쳐 볼 때만 뜻이 있다 */}
          {draft.days > 1 && mapDay === 'all' && (
            <span className="text-hint basis-full text-[12px]">마커 번호는 “일차-순서”예요</span>
          )}
        </div>

        <CourseMap places={mapPlaces} routes={mapRoutes} levels={mapLevels} />

        {/* 색이 무엇을 뜻하는지 적어둔다. 색만 두면 무엇의 색인지 알 수 없다 */}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
          {(
            [
              { level: 'QUIET', label: '한적' },
              { level: 'MODERATE', label: '보통' },
              { level: 'CROWDED', label: '붐빔' },
            ] as const
          ).map((item) => (
            <span key={item.level} className="flex items-center gap-1.5">
              <span
                className={`h-2.5 w-2.5 flex-none rounded-full ${LEVEL_SOLID[item.level]}`}
                aria-hidden="true"
              />
              <span className="text-hint text-[12px]">{item.label}</span>
            </span>
          ))}
        </div>
      </section>

      {/* 긴 목록의 양 끝을 잇는다. 진단 화면과 같은 장치 — 이유는 ListEdgeJump 주석에 */}
      <div id="draft-top" className="scroll-mt-20" />

      {dayNumbers.map((day) => {
        const slots = draft.slots.filter((slot) => slot.day === day)
        const visitDate = slots[0]?.visitDate

        return (
          <section key={day} className="flex flex-col gap-2.5">
            <div className="flex items-baseline gap-2 px-1">
              <h2 className="text-fg m-0 text-[15px] font-semibold">{day}일차</h2>
              {visitDate && (
                <span className="text-hint text-[12.5px]">
                  {formatCompactDate(visitDate)} {formatWeekday(visitDate)} · {slots.length}곳
                </span>
              )}
              {/*
                "코스 끝으로"는 <b>1일차 줄에만</b> 얹는다. 일차마다 두면 스크롤할 때
                같은 버튼이 반복해 나타나 목록의 리듬을 끊는다. 목록이 시작되는 그 줄이
                한 번 눌러 끝으로 갈 자리다.
              */}
              {day === 1 && (
                <span className="ml-auto">
                  <ListEdgeJump targetId="draft-bottom" direction="down" label="코스" />
                </span>
              )}
            </div>

            {/*
              후보가 모자라 비는 일차가 나올 수 있다. 억지로 채우는 대신 빈 자리라고 말하고
              사용자가 편집 화면에서 채우게 둔다 — 조건에 안 맞는 곳을 끼워 넣는 것보다 낫다.
            */}
            {slots.length === 0 ? (
              <p className={`${CARD} m-0 px-4 py-3.5 text-[13px] leading-[1.6]`}>
                이 날은 조건에 맞는 곳을 더 찾지 못했어요.
                <br />
                다음 화면에서 직접 담아보세요.
              </p>
            ) : (
              /*
                키를 day-order로 만든다. 장소 id만 쓰면 여러 날에 같은 곳이 담겼을 때
                키가 겹쳐 React가 항목을 복제하거나 잃는다 — 코스 편집에서 실제로 겪은 결함이다.
                서버가 day와 order를 주므로 그 짝이 이미 고유하다.
              */
              <ul className="m-0 flex list-none flex-col gap-2.5 p-0">
                {slots.map((slot) => (
                  <DraftSlotCard key={`${slot.day}-${slot.order}`} slot={slot} />
                ))}
              </ul>
            )}
          </section>
        )
      })}

      <div className="flex justify-end px-1">
        <ListEdgeJump targetId="draft-top" direction="up" label="코스" />
      </div>
      <div id="draft-bottom" className="scroll-mt-20" />

      <div className="mt-2 flex flex-col gap-2.5 pb-4">
        <button type="button" className={PRIMARY_BUTTON} onClick={onStart}>
          이 코스로 시작하기
        </button>
        {/*
          같은 답으로 다시 부르면 다른 코스가 온다. 서버가 상위 후보군에서 가중 무작위로
          뽑기 때문이다 — 모든 사용자에게 같은 곳을 추천하면 그곳이 새로운 혼잡지가 된다.
          그 성질을 숨기지 않고 버튼으로 내놓는다.
        */}
        <button type="button" className={SECONDARY_BUTTON} onClick={onReroll}>
          다른 코스도 발견하기
        </button>
        <button
          type="button"
          className="press text-hint hover:text-muted h-11 cursor-pointer bg-transparent text-[13.5px] font-medium"
          onClick={onEditAnswers}
        >
          답변 다시 고르기
        </button>
      </div>
    </div>
  )
}

/**
 * 초안 슬롯 한 장.
 *
 * <h3>⚠️ 추천도를 두지 않는다 (2026-08-29)</h3>
 * 예전에는 오른쪽에 추천도(22px)와 그 아래 항목별 구성 내역을 펴 두었다. 걷어낸 이유는
 * <b>추천도가 이 화면의 값이 아니기 때문</b>이다.
 *
 * <p>CLAUDE.md의 정의대로 추천도는 <b>"그곳을 대안으로 얼마나 미는가"</b>이고,
 * 원래 장소가 있어야 성립하는 <b>관계값</b>이다. 여기 담긴 곳들은 대체된 것이 아니라
 * 설문 답으로 처음부터 고른 것이라, 무엇에 대한 대안인지가 없다.
 *
 * <p>추천도 구성 내역(데이터 활용을 증명하는 장치)은 <b>대안 시트가 그대로 들고 있다</b>.
 * 그쪽은 원래 장소가 있어 관계값이 성립하는 유일한 자리다.
 *
 * <p>남긴 것: 순서 번호 · 이름 · 분류 · <b>한적도 배지</b>. 한적도는 관계값이 아니라
 * 원본 지표라 장소와 날짜만 있으면 성립하므로 어디서든 말할 수 있다.
 * 근거 문장도 남긴다 — 그 곳이 왜 이 코스에 들어왔는지는 여전히 말해야 한다.
 */
function DraftSlotCard({ slot }: { slot: DraftSlot }) {
  return (
    /*
      ⚠️ 세로로 조인 카드다. 예전에는 바깥이 flex-col(gap-2.5·p-4)이고 근거 문장이
      들여쓴 문단으로 한 줄 더 내려와, 한 장이 화면의 상당 부분을 먹었다.
      담긴 곳이 5~8곳이면 그것만으로 스크롤이 길어진다.

      지금은 번호와 본문이 한 줄로 나란히 서고 안쪽만 촘촘하다(p-3.5·gap-1).
    */
    <li className={`${CARD} flex items-start gap-3 p-3.5`}>
      {/* 순서 번호는 눈금이다. 혼잡 신호는 옆의 배지가 맡으므로 색은 브랜드색 하나로
          통일한다. 밝은 틸 위에는 흰 글자가 안 보여 잉크를 얹는다 */}
      <span
        className="bg-brand text-fg mt-0.5 grid h-6 w-6 flex-none place-items-center rounded-full font-mono text-[11.5px] font-semibold"
        aria-hidden="true"
      >
        {slot.order}
      </span>

      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="text-fg text-[15px] font-semibold tracking-[-0.01em]">
          {slot.place.name}
        </span>
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-hint text-[12.5px]">{slot.place.categoryName}</span>
          <CongestionBadge
            level={slot.level}
            label={slot.levelLabel}
            quietness={slot.quietness}
            size="sm"
          />
        </div>

        {/*
          ⚠️ <b>근거 문장을 그리지 않는다.</b> 서버는 여전히 보내지만(slot.reason) 화면은 쓰지 않는다.

          한 카드에 말이 너무 많았다. 분류·한적도 배지·근거가 세 줄로 쌓였는데, 근거가
          말하던 것("역사·유적 · 예상 혼잡 낮음")은 <b>바로 윗줄이 이미 하는 말</b>이었고,
          거리만 남겨도 5~8장이 이어지면 읽히지 않는 잔글씨가 됐다.

          <p>그렇다고 근거가 사라진 것은 아니다 — 장소마다 <b>한적도 배지</b>가 있고,
          위에 <b>코스 총점</b>과 "취향은 챙기고, 붐빔은 살짝 비켜간 코스예요"가 있다.
          항목별 반영 비율을 펴 보이는 자리는 <b>대안 시트</b>다(CLAUDE.md 점수 체계) —
          거기는 원래 장소가 있어 추천도라는 관계값이 성립하는 유일한 곳이다.

          <p>서버 필드를 지우지는 않았다. {@code DraftedSlot}이 "모든 슬롯에 근거가 있다"를
          보장하고 그 불변식을 시험이 지키고 있어, 화면 사정으로 도메인을 흔들 이유가 없다.
          기능설명서나 나중에 다른 자리에서 쓸 수도 있다.
        */}
      </div>
    </li>
  )
}
