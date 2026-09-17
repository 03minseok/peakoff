import { useEffect, useMemo, useRef, useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { AlternativeSheet } from '../components/AlternativeSheet'
import type { AcceptedPick } from '../components/AlternativeSheet'
import { CongestionBadge } from '../components/CongestionBadge'
import { CourseMap } from '../components/CourseMap'
import { ListEdgeJump } from '../components/ListEdgeJump'
import { PlaceDetailSheet } from '../components/PlaceDetailSheet'
import { PlaceThumbnail } from '../components/PlaceThumbnail'
import { LEVEL_COLOR_VAR, LEVEL_SOLID } from '../components/levelStyles'
import { CARD, CARD_RAISED, NOTICE, PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/styles'
import { PEAK_BASIS_NOTE } from '../constants/copy'
import { regionNameOf } from '../constants/regions'
import { commonScoredDays, currentDiagnosis, toSlots, useDiagnosis } from '../hooks/useDiagnosis'
import { withJosa } from '../utils/josa'
import { ChevronDown } from '../components/icons'
import { HintDot } from '../components/HintDot'

import { fetchDateAlternatives, rescheduleCourse, reportUsageEvent } from '../services/api'
import { planKeyOf } from '../services/alternativeCache'
import { useTrip } from '../state/tripContext'
import type { CongestionLevel, DateAlternatives, DiagnosedSlot, SlotReschedule } from '../types/api'
import { recallSwapEvidence } from '../services/swapEvidence'
import { daysBetween, formatCompactDate, formatKoreanDate, formatWeekday, today } from '../utils/date'

/**
 * 기준 날짜 앞뒤로 며칠씩 살펴볼지. 3이면 창은 7일이다.
 *
 * <p>넓게 열면 "두 주 뒤가 가장 한적합니다" 같은, 실행할 수 없는 제안이 위로 올라온다.
 * 여행 날짜를 옮길 수 있는 폭은 보통 주말 하나를 넘지 않는다.
 */
const DATE_SEARCH_RANGE = 3

/**
 * 장소 카드가 바뀔 때 사라지고 나타나는 길이(ms). <b>이 숫자 하나로 둘 다 정한다</b> —
 * 사라지는 쪽이 끝난 뒤에 실제로 코스를 바꾸므로 CSS(.pk-card-in / .pk-card-out, --card-motion)와 같은 값을 봐야 한다.
 * 천천히 하려면 이 값을 키운다. 곡선은 index.css에 있다(나타남 ease-out · 사라짐 ease-in-out).
 */
const CARD_MOTION_MS = 900

interface SheetTarget {
  day: number
  index: number
  placeId: string
  placeName: string
  visitDate: string
  /**
   * 지금 이 자리의 한적도. 후보가 더 나은지 비교해 보여주기 위해 함께 넘긴다.
   *
   * <b>null이면 시트가 다른 모드로 열린다.</b> 음식점·숙박처럼 예측 대상이 아닌 자리에서는
   * 추천도를 매길 수 없어, 추천 대신 가까운 같은 분류 장소를 보여준다.
   */
  quietness: number | null
  level: CongestionLevel | null
}

/** 날짜 목록의 한 줄. 원안·적용된 날짜·나머지 후보를 같은 모양으로 다루기 위한 형태 */
interface DateRow {
  date: string
  /** 예측 자료가 없는 날은 null. 0으로 오지 않는다 — 0은 "매우 붐빔"이다 */
  quietness: number | null
  level: CongestionLevel | null
  levelLabel: string | null
  /** 원안 날짜 대비 한적도 증가폭. 음수면 그날이 더 붐빈다. 자료가 없으면 null */
  improvement: number | null
  /** 점수가 없는 이유를 사람이 읽는 문장. 있으면 화면이 그대로 띄운다 */
  gapMessage?: string | null
  /** 지금 코스에 적용된 날짜 */
  current: boolean
  /** 사용자가 처음 고른 날짜 */
  base?: boolean
  /** 여행 날짜로 고를 수 있는가. 지난 날짜와 자료 없는 날은 false */
  selectable?: boolean
}

export function DiagnosisPage() {
  const navigate = useNavigate()
  const { state, replacePlace, markBaseline, changeStartDate, moveToDay, swapSlots } = useTrip()
  const plan = state.plan

  const [dates, setDates] = useState<DateAlternatives | null>(null)
  const [sheet, setSheet] = useState<SheetTarget | null>(null)
  /*
    사라지는 중인 카드들의 key. 비어 있지 않은 동안은 다른 바꾸기를 받지 않는다 — 흐려지는 카드를 또 누르면
    이미 예약된 변경과 겹친다. 실제 변경 뒤 재진단이 도착해 새 카드가 그려질 때 비운다(아래 useEffect).
    변경 직후에 비우면 재진단이 오기 전 한 박자 동안 옛 카드가 다시 선명해진다.
  */
  const [leaving, setLeaving] = useState<ReadonlySet<string>>(() => new Set())
  /*
    제안 티켓을 펼친 카드들(cardKeyOf). &lt;details&gt;를 쓰지 않는 이유: 티켓이 카드 <b>전체 폭</b>(사진 아래부터 버튼 아래까지)을 써야 해서
    여닫는 줄(이름 열 안)과 펼쳐지는 티켓(카드 한 줄 아래)이 DOM에서 떨어져 있다. key가 카드 단위라 옮기거나 교체해 카드가 바뀌면 저절로 닫힌다.
  */
  const [openTickets, setOpenTickets] = useState<ReadonlySet<string>>(() => new Set())
  const toggleTicket = (key: string) =>
    setOpenTickets((prev) => {
      const next = new Set(prev)
      if (next.has(key)) {
        next.delete(key)
      } else {
        next.add(key)
      }
      return next
    })
  const leaveTimer = useRef<number | null>(null)
  useEffect(() => () => {
    if (leaveTimer.current !== null) {
      window.clearTimeout(leaveTimer.current)
    }
  }, [])

  /**
   * 상세를 띄운 장소. null이면 창이 닫힌 상태다.
   *
   * <p>슬롯을 통째로 들고 있는 이유: 창이 이름·분류·사진·한적도를 함께 그린다.
   * id만 들고 있으면 그것들을 다시 찾아야 하는데, 목록이 이미 갖고 있는 값이다.
   */
  const [detail, setDetail] = useState<DiagnosedSlot | null>(null)

  /**
   * 좁은 화면에서 날짜 목록을 펼쳤는가. 넓은 화면에서는 이 값을 보지 않는다.
   *
   * <p>기본값이 <b>접힘</b>이다. 펼쳐 두면 이 카드 하나가 좁은 화면을 다 먹어
   * 정작 고쳐야 할 일자별 목록이 한참 아래로 밀린다. 대신 접힌 상태에서도
   * "언제로 옮기면 얼마나 좋아지는지" 한 줄은 남겨 둔다.
   */
  const [datesOpen, setDatesOpen] = useState(false)

  // 주소로 바로 들어온 경우 원안이 비어 있다. 지금 코스를 원안으로 삼는다.
  useEffect(() => {
    if (plan && state.days.length > 0 && state.baseline === null) {
      markBaseline()
    }
  }, [plan, state.days, state.baseline, markBaseline])

  const current = useDiagnosis(plan, state.days)
  // 원안은 그때의 날짜(baseline.plan)로 진단한다. 지금 날짜로 계산하면
  // 날짜를 옮겨 얻은 개선이 원안에도 반영돼 차이가 사라진다.
  const baseline = useDiagnosis(state.baseline?.plan ?? null, state.baseline?.days ?? null)

  /*
    개선폭을 <b>둘로 쪼개기 위한</b> 재진단. 양쪽에서 모두 점수가 매겨진 자리만 남겨 원안을 다시 매기면,
    "실제로 잰 개선"과 "예상 혼잡 자료가 없는 칸이 빠져서 올라 보이는 몫"이 갈린다.
    분모가 같을 때는 commonScoredDays가 null이라 훅이 idle이다 — 그때는 호출이 나가지 않는다.
  */
  const commonDays = useMemo(
    () => commonScoredDays(currentDiagnosis(baseline), currentDiagnosis(current)),
    [baseline, current],
  )
  const baselineOnCommon = useDiagnosis(
    commonDays ? (state.baseline?.plan ?? null) : null,
    commonDays,
  )

  /*
   * 날짜 대안에 넘길 방문 목록.
   *
   * 진단이 쓰는 toSlots를 그대로 쓴다. 일차를 매기는 규칙이 두 벌이 되면
   * 같은 코스인데 진단 화면과 날짜 대안의 숫자가 어긋난다.
   *
   * 예전에는 Set으로 중복을 없앤 장소 목록이었다. 두 가지가 틀렸다 —
   * 일차가 사라져 2일차 장소도 시작일로 계산됐고, 이틀 연속 들르는 곳이
   * 한 번만 반영돼 코스 평균이 실제 일정과 달랐다.
   */
  const visits = useMemo(() => toSlots(state.days), [state.days])

  /*
   * 아래 훅들은 반드시 조기 반환(Navigate)보다 <b>위</b>에 있어야 한다.
   * 훅은 매 렌더 같은 순서로 불려야 하는데, 반환문 아래에 두면 plan이 없는 렌더에서만
   * 건너뛰어져 순서가 어긋난다. 그래서 diagnosis도 여기서 미리 꺼낸다.
   */
  const diagnosis = currentDiagnosis(current)

  /* 재진단이 도착하면 사라지던 카드 표시를 거둔다(새 카드는 key가 달라 pk-card-in으로 떠오른다) */
  useEffect(() => {
    setLeaving((prev) => (prev.size === 0 ? prev : new Set()))
  }, [diagnosis])

  /*
   * 지도에 넘길 것들.
   *
   * useMemo가 필수다. 매 렌더 새 객체를 만들면 CourseMap의 다시 그리기 effect가
   * 값이 그대로인데도 매번 돌아, 마커 수십 개를 지웠다 다시 만든다.
   *
   * 좌표는 진단 응답이 들고 있다(slot.place). 장소 목록을 따로 부르지 않는다 —
   * 코스에 담긴 곳만 그리면 되고, 그건 이미 손에 있다.
   */
  /**
   * 지도에 그릴 일차. <b>한 번에 하루만 그린다.</b>
   *
   * <p>여러 날을 겹쳐 두면 선이 서로를 가로질러 "어느 날 어디를 도는지"가 오히려 안 보인다.
   * 마커 번호도 날마다 1부터 다시 시작해 같은 숫자가 여러 개 뜬다.
   */
  const [mapDay, setMapDay] = useState(1)

  /*
   * 고른 일차가 코스보다 뒤일 수 있다. 2일차를 보다가 편집에서 당일치기로 줄이면
   * 그렇다. 그때 그대로 두면 지도가 빈 채로 남아 "장소가 없어졌다"로 읽힌다.
   * 상태를 effect로 되돌리는 대신 <b>쓸 때 가둔다</b> — 되돌리면 한 번 더 그려진다.
   */
  const safeDay = diagnosis ? Math.min(mapDay, diagnosis.days) : mapDay

  const mapPlaces = useMemo(
    () =>
      diagnosis
        ? diagnosis.slots.filter((slot) => slot.day === safeDay).map((slot) => slot.place)
        : [],
    [diagnosis, safeDay],
  )

  /** 그 날의 방문 순서 하나. 배열 하나만 넘기므로 마커 번호가 "1, 2, 3"으로 매겨진다 */
  const mapRoutes = useMemo(
    () =>
      diagnosis
        ? [
            diagnosis.slots
              .filter((slot) => slot.day === safeDay)
              .sort((a, b) => a.order - b.order)
              .map((slot) => slot.place.id),
          ]
        : [],
    [diagnosis, safeDay],
  )

  /**
   * 마커 색을 정하는 표. 진단 화면에서만 넘긴다 — 편집 화면은 점수를 숨긴다.
   *
   * 등급이 없는 장소는 표에서 뺀다. 넣을 색이 없어서다 — 임의로 한 색을 고르면
   * 지도에서 그 장소의 혼잡도를 우리가 안다고 말하는 셈이 된다.
   */
  const mapLevels = useMemo(
    () =>
      diagnosis
        ? Object.fromEntries(
            diagnosis.slots
              .filter((slot) => slot.level !== null)
              .map((slot) => [slot.place.id, slot.level as CongestionLevel]),
          )
        : {},
    [diagnosis],
  )

  /**
   * 날짜 창의 한가운데. <b>원안 날짜</b>이지 지금 적용된 날짜가 아니다.
   *
   * <p>적용된 날짜를 기준으로 삼으면 옮길 때마다 창이 따라 움직인다. 두 번 옮기면
   * 원래 날짜가 창 밖으로 나가 되돌아갈 방법이 사라진다. 원안에 고정하면 후보가 늘 같아서
   * 몇 번을 옮겨도 되돌아갈 수 있고, 개선폭도 "원안 대비"라는 하나의 기준으로 읽힌다.
   */
  /*
    ■ 기간 안 날짜 재배치 (2026-09-17)

    TIME OFF가 여행 날짜를 통째로 미는 것과 달리, 여행 기간은 그대로 두고 장소 하나만 기간 안의
    다른 날로 옮기는 제안이다 — "3박 4일 안에 불국사는 가고 싶다"인 사람을 위한 자리.

    <p>⚠️ <b>진단이 끝난 뒤에만 부른다.</b> 첫 코스는 사용자의 의도를 존중한다 — 진단 전에 이 제안이
    보이면 코스를 짜는 동안 시스템이 끼어드는 것이 된다. 칸이 바뀌면(옮김·교체) 다시 부른다.

    <p>곁들이는 정보다. 실패하면 조용히 비운다 — 진단 화면을 막지 않는다.
  */
  const [reschedule, setReschedule] = useState<SlotReschedule | null>(null)
  const diagnosisReady = current.phase === 'loaded'
  useEffect(() => {
    if (!plan || !diagnosisReady || visits.length === 0) {
      setReschedule(null)
      return
    }
    const controller = new AbortController()
    rescheduleCourse(
      { region: plan.region, startDate: plan.startDate, nights: plan.nights, slots: visits },
      controller.signal,
    )
      .then(setReschedule)
      .catch(() => setReschedule(null))
    return () => controller.abort()
  }, [plan, visits, diagnosisReady])
  /** 관리자 통계의 수락 기록(익명). 되돌리기는 수락이 아니라 보내지 않는다 — applyDate와 같은 이유 */
  const reportReschedule = (placeId: string, source: 'MOVE' | 'SWAP') => {
    if (reschedule?.recommendationId) {
      reportUsageEvent({
        type: 'TIME_OFF_ACCEPTED',
        recommendationId: reschedule.recommendationId,
        placeId,
        source,
      })
    }
  }
  const suggestionOf = (day: number, order: number) =>
    reschedule?.suggestions.find((s) => s.day === day && s.order === order) ?? null

  const baseDate = state.baseline?.plan.startDate ?? plan?.startDate ?? null

  useEffect(() => {
    if (!baseDate || visits.length === 0) {
      return
    }
    const controller = new AbortController()

    fetchDateAlternatives(visits, baseDate, DATE_SEARCH_RANGE, controller.signal)
      .then(setDates)
      // 날짜 제안은 곁들이는 정보다. 실패해도 진단 결과까지 막지 않는다.
      .catch(() => setDates(null))

    return () => controller.abort()
    // 적용 날짜(plan.startDate)는 의존성이 아니다 — 옮겨도 창이 움직이면 안 된다.
  }, [baseDate, visits])

  if (!plan) {
    return <Navigate to="/plan" replace />
  }
  if (state.days.length === 0 || state.days.every((day) => day.length === 0)) {
    return <Navigate to="/course" replace />
  }

  /*
    총점을 <b>숫자로 말해도 되는지는 서버가 정한다.</b> 진단된 칸이 둘 미만이거나
    예측 대상 관광지의 절반에 못 미치면 거짓으로 온다 — 관광지 셋 중 하나만 진단된 코스에서
    그 하나를 "코스 총점"이라 부를 수는 없기 때문이다.

    ⚠️ 그때도 totalQuietness에는 값이 있다. <b>저장에 쓰라고 남긴 것</b>이지 띄우라는 뜻이 아니다.
  */
  const showTotal = diagnosis?.totalPresentable === true
  const baselineShowsTotal = baseline.phase === 'loaded' && baseline.diagnosis.totalPresentable
  const baselineTotal = baselineShowsTotal ? baseline.diagnosis.totalQuietness : null
  /*
    총점은 <b>없을 수 있다.</b> 진단된 칸이 하나도 없는 코스(밥집만 담은 경우)가 그렇다.
    한쪽이라도 비면 개선폭이라는 값이 성립하지 않으므로 0으로 둔다 — 아래에서 그리지 않는다.

    양쪽 다 <b>보여줄 수 있는 총점</b>일 때만 견준다. 한쪽이 근거가 얇으면 그 차이가
    코스가 나아진 것인지 진단된 칸이 달라진 것인지 가릴 수 없다.
  */
  const total = showTotal ? (diagnosis?.totalQuietness ?? null) : null
  const improvement = total !== null && baselineTotal !== null ? total - baselineTotal : 0

  /**
   * 평균을 낸 <b>칸 수가 달라졌는가</b>. 달라졌으면 위 개선폭은 다른 분모의 두 값을 뺀 것이다.
   *
   * <p>예상 혼잡 자료가 없는 곳(발견 카드·근처 목록)으로 바꾸면 그 칸이 분모에서 빠진다.
   * 사람이 바꾸는 자리는 대개 가장 붐비는 칸이라, 제일 낮은 점수가 평균에서 사라지며 총점이 저절로 오른다 —
   * <b>코스가 한적해진 것이 아니라 못 매긴 칸이 하나 는 것</b>이다(실측: 99.6%가 오르고 중앙값 +4,
   * {@code analysis/concentration-curve/}).
   *
   * <p>⚠️ <b>여기서는 숫자를 감추지 않는다.</b> 이 화면은 바꿔 보며 결과를 확인하는 자리라
   * 값이 사라지면 방금 누른 것이 어떻게 됐는지 알 수 없다. 대신 <b>색을 물린다</b> —
   * 한적 색은 잰 방법이 같을 때만 준다. 최종 화면은 반대로 색을 그대로 두고 모수를 라벨에 적는다.
   */
  const denominatorChanged =
    baselineShowsTotal && diagnosis !== null
      ? baseline.diagnosis.diagnosedCount !== diagnosis.diagnosedCount
      : false

  /**
   * 개선폭을 둘로 쪼갠 값. 쪼갤 수 없으면 null이다.
   *
   * <p>{@code scored}는 <b>원래 한적도가 있던 자리들만</b>으로 잰 개선 — 날짜를 옮겼거나 예측 있는 곳으로
   * 바꿔 실제로 나아진 몫이다. {@code dropped}는 예상 혼잡 자료가 없는 칸이 분모에서 빠져 올라 보이는 몫이다.
   * 둘을 더하면 위에 적힌 개선폭이 된다 — 화면이 그 등식을 그대로 보여준다.
   *
   * <p>색은 {@code scored}에만 준다. {@code dropped}는 잰 것이 아니라 <b>분모가 달라져 생긴 차이</b>라
   * 회색으로 둔다.
   */
  const split = (() => {
    const commonBase = currentDiagnosis(baselineOnCommon)?.totalQuietness ?? null
    if (!denominatorChanged || commonBase === null || total === null || baselineTotal === null) {
      return null
    }
    return { scored: total - commonBase, dropped: commonBase - baselineTotal }
  })()

  /** 부호를 붙인 표시. 0은 부호 없이 적는다 — "+0"은 오른 것처럼 읽힌다. */
  const signed = (value: number) => (value > 0 ? `+${value}` : `${value}`)

  /*
    총점을 못 보여줄 때 대신 펴는 한 줄. 셀 수 있는 것만 말한다.
    예: "한적 2곳 · 보통 1곳 · 자료 없음 3곳"
  */
  const summaryLine = (() => {
    const c = diagnosis?.levelCounts
    if (!c) {
      return '예상 혼잡을 확인했어요'
    }
    const parts: string[] = []
    if (c.quiet > 0) parts.push(`한적 ${c.quiet}곳`)
    if (c.moderate > 0) parts.push(`보통 ${c.moderate}곳`)
    if (c.crowded > 0) parts.push(`붐빔 ${c.crowded}곳`)
    const unknown = c.notForecasted + c.outOfForecastDate
    if (unknown > 0) parts.push(`자료 없음 ${unknown}곳`)
    return parts.join(' · ')
  })()
  const dateMoved =
    state.baseline !== null && state.baseline.plan.startDate !== plan.startDate

  /*
    원안 날짜도 같은 줄로 그린다. 서버는 창에서 기준일을 빼고 보내므로 여기서 도로 넣는다.
    이게 곧 <b>되돌아갈 줄</b>이다 — 따로 "되돌리기" 버튼을 만들지 않고 목록 안에 둔다.
    같은 일을 하는 조작이 화면 두 곳에 있으면 어느 쪽이 진짜인지 흔들린다.
  */
  const todayDate = today()
  const dateRows: DateRow[] = dates
    ? [
        {
          date: dates.selectedDate,
          quietness: dates.selectedQuietness,
          level: dates.selectedLevel,
          levelLabel: dates.selectedLevelLabel,
          // 자기 자신과의 차이라 늘 0이다. 자료가 없으면 비교할 것도 없다.
          improvement: dates.selectedQuietness === null ? null : 0,
          gapMessage: null,
          // 원안 날짜는 서버 목록에 없어 여기서 직접 판단한다. 지난 날로 여행을 갈 수는 없다.
          selectable: dates.selectedDate >= todayDate,
          current: false,
        },
        /*
         * 후보 날짜의 selectable은 <b>서버가 준 값을 그대로 쓴다.</b>
         * 화면이 다시 계산하면 "지난 날짜"와 "예측 범위 밖"이라는 두 판단이 두 곳에 생기고,
         * 예측 창이 바뀔 때 한쪽만 고쳐진다.
         */
        ...dates.options.map((option) => ({ ...option, current: false })),
      ]
        .map((row) => ({
          ...row,
          /** 지금 코스에 적용된 날짜 */
          current: row.date === plan?.startDate,
          /** 사용자가 처음 고른 날짜. 여기로 돌아올 수 있어야 한다 */
          base: row.date === dates.selectedDate,
        }))
        .sort((a, b) => a.date.localeCompare(b.date))
    : []

  /**
   * 접을 만한 날짜 목록이 있을 때만 그 값, 아니면 null.
   *
   * <p>불리언이 아니라 값으로 두는 이유: 타입스크립트가 dates의 null 여부를
   * 불리언 변수로는 좁히지 못한다.
   */
  const toggleableDates = dates && dates.options.length > 0 ? dates : null

  /**
   * 가장 많이 좋아지는 날. 접혀 있을 때 한 줄로 보여준다.
   *
   * <p><b>서버가 고른 날을 그대로 쓴다.</b> 예전에는 화면이 목록을 훑어 직접 골랐는데,
   * 그러면 "무엇이 가장 나은가"라는 판단이 서버와 화면 두 곳에 생긴다. 동점 처리 규칙
   * (기준일에 가까운 날 → 이른 날)까지 양쪽에 두면 언젠가 갈라진다.
   *
   * <p>서버는 고를 수 있고 실제로 나아지는 날만 후보로 본다. 그런 날이 없으면 null이다.
   */
  const bestDate =
    dates?.bestDate === null || dates === null
      ? null
      : (dates.options.find((option) => option.date === dates.bestDate) ?? null)

  // 원안과 같은 자리(일차·순서)에 다른 장소가 들어갔으면 교체된 것이다.
  /**
   * 원안에 없던 장소인가 — 대안·발견·근처로 <b>바꿔 넣은</b> 자리.
   *
   * <p>⚠️ 자리(일차·순서)가 아니라 <b>장소</b>로 본다 (2026-09-17). 날짜 재배치로 장소를 다른 날로 옮기면
   * 뒤 칸들의 순서가 밀리는데, 자리로 견주면 바꾸지도 않은 칸에 "교체함"이 붙는다.
   */
  function isSwapped(_day: number, _order: number, placeId: string) {
    return state.baseline !== null && !state.baseline.days.flat().includes(placeId)
  }

  /** 원안에서 이 장소가 있던 일차. 없으면 null. 날짜를 옮긴 칸의 칩과 되돌리기가 쓴다 */
  function baselineDayOf(placeId: string): number | null {
    const index = state.baseline?.days.findIndex((ids) => ids.includes(placeId)) ?? -1
    return index >= 0 ? index + 1 : null
  }

  /**
   * 카드 key — 장소 id · 일차 · <b>그 날 같은 장소 중 몇 번째인가</b>. 순서(order)를 넣지 않는 이유: 한 곳을 다른 날로 옮기면
   * 같은 날 뒤 칸들의 순서가 당겨지는데, 순서가 key에 있으면 바꾸지도 않은 그 카드들까지 새로 떠오른다.
   */
  function cardKeyOf(day: number, order: number, placeId: string): string {
    const before = (diagnosis?.slots ?? []).filter(
      (other) => other.day === day && other.order < order && other.place.id === placeId,
    ).length
    return `${placeId}-${day}-${before}`
  }

  /**
   * 카드를 먼저 흐리게 한 뒤(CARD_MOTION_MS) 코스를 바꾼다. 줄인 동작 설정이면 기다리지 않는다.
   * 이미 사라지는 중이면 받지 않는다.
   */
  function leaveThen(keys: string[], apply: () => void) {
    if (leaving.size > 0) {
      return
    }
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    if (reduce) {
      apply()
      return
    }
    setLeaving(new Set(keys))
    leaveTimer.current = window.setTimeout(() => {
      leaveTimer.current = null
      apply()
    }, CARD_MOTION_MS)
  }

  function handleSelectAlternative(placeId: string, pick?: AcceptedPick) {
    if (!sheet) {
      return
    }
    const target = sheet
    const leavingKey = cardKeyOf(target.day, target.index + 1, target.placeId)
    setSheet(null)
    leaveThen([leavingKey], () => replacePlace(target.day, target.index, placeId))
    // days가 바뀌면 useDiagnosis가 다시 돌아 자동으로 재진단된다.

    // 관리자 통계의 수락 기록(익명). 추천 카드를 골랐을 때만 — 근처 장소는 추천이 아니다.
    if (pick) {
      reportUsageEvent({
        type: 'PLACE_OFF_ACCEPTED',
        recommendationId: pick.recommendationId,
        placeId,
        position: pick.position,
      })
    }
  }

  /**
   * 날짜를 옮긴다. 장소는 그대로.
   *
   * <p>원안으로 <b>되돌리는</b> 것은 수락이 아니라 기록하지 않는다 — 되돌리기까지 세면
   * 한 번의 이동이 두 번의 수락이 된다. 옮긴 일수는 서버가 답한 기준일에서 잰다.
   */
  function applyDate(date: string, isBase: boolean) {
    changeStartDate(date)
    if (!isBase && dates?.recommendationId) {
      reportUsageEvent({
        type: 'TIME_OFF_ACCEPTED',
        recommendationId: dates.recommendationId,
        dayShift: daysBetween(dates.selectedDate, date),
      })
    }
  }

  /*
   * 교체한 자리를 원안의 장소로 되돌린다.
   *
   * <p>새 액션을 만들지 않고 {@code replacePlace}를 그대로 쓴다 — 되돌리기도 결국
   * "그 자리에 다른 장소를 넣는 것"이고, 넣을 값은 원안에 이미 적혀 있다.
   * 되돌리기 전용 경로를 만들면 코스를 바꾸는 길이 둘로 갈라져 나중에 한쪽만 고쳐진다.
   *
   * <p>원안이 없거나(진단 전) 그 자리가 비어 있으면 아무것도 하지 않는다.
   * 이 버튼은 교체된 자리에만 서므로 실제로는 걸리지 않지만, 되돌릴 곳을 못 찾았을 때
   * 엉뚱한 장소를 넣는 것보다 가만히 있는 편이 안전하다.
   */
  function handleRevert(day: number, order: number) {
    const inCourse = state.days.flat()
    const atPosition = state.baseline?.days[day - 1]?.[order - 1]
    /*
      자리의 원안 장소가 날짜 재배치로 다른 날에 살아 있으면 그것을 되돌려 넣을 수 없다(두 번 들어간다).
      그때는 코스에서 사라진 원안 장소 — 곧 이 자리에 바꿔 넣으며 밀려난 곳 — 를 되돌린다.
    */
    const original =
      atPosition !== undefined && !inCourse.includes(atPosition)
        ? atPosition
        : state.baseline?.days.flat().find((id) => !inCourse.includes(id))
    if (original === undefined) {
      return
    }
    const here = diagnosis?.slots.find((slot) => slot.day === day && slot.order === order)
    leaveThen(here ? [cardKeyOf(day, order, here.place.id)] : [], () => replacePlace(day, order - 1, original))
  }

  const crowdedCount = diagnosis
    ? diagnosis.slots.filter((slot) => slot.level === 'CROWDED').length
    : 0
  const quietCount = diagnosis
    ? diagnosis.slots.filter((slot) => slot.level === 'QUIET').length
    : 0

  /*
   * 이 화면에서 나가는 두 갈래. 화면 두 곳에 놓지만 정의는 하나다.
   *
   * 좁은 화면에서는 아래에 붙어 따라오고, 넓은 화면에서는 종합 지수 바로 아래에 선다.
   * 자리가 달라 감싸는 것이 다를 뿐 하는 일은 같으므로, 두 번 적어두면
   * 문구나 이동 경로를 고칠 때 한쪽만 바뀐다. 둘 중 하나는 항상 display:none이라
   * 화면에도 보조기술에도 버튼은 한 벌로 보인다.
   *
   * <b>돌아가기를 작게 두는 이유</b>: 이 화면의 목적은 진단 결과를 보고 다음으로 가는 것이다.
   * 두 버튼을 같은 크기로 두면 "어느 쪽이 기본인가"가 흐려져, 매번 읽고 고르게 된다.
   * 되돌아가는 길은 있되 눈에 먼저 걸리지는 않아야 한다.
   *
   * 코스 편집으로 돌아가도 원안(baseline)은 그대로 남는다 — 장소를 더 담고 다시 와도
   * "원안 대비 개선폭"의 기준이 흔들리지 않는다.
   */
  const stepActions = (
    <div className="flex gap-2">
      <button
        type="button"
        className={`${SECONDARY_BUTTON} flex-none px-5`}
        onClick={() => navigate('/course')}
      >
        돌아가기
      </button>
      <button
        type="button"
        className={`${PRIMARY_BUTTON} flex-1`}
        onClick={() => navigate('/result')}
      >
        최종 코스 확인하기
      </button>
    </div>
  )

  return (
    // lg부터 읽기 폭(max-w-read)을 풀어 대시보드 폭으로 넓힌다
    <div className="mx-auto flex w-full max-w-read flex-col gap-4.5 lg:max-w-app">
      {/*
        코스 편집으로 돌아가는 길은 아래 "돌아가기" 하나뿐이다.
        같은 일을 하는 조작이 화면 두 곳에 있으면 어느 쪽이 진짜인지 흔들리고,
        위쪽 링크는 다음 단계 버튼과 멀리 떨어져 있어 짝으로 읽히지도 않았다.
      */}
      <header>
        <h1 className="text-fg text-xl font-bold tracking-tight">진단 결과</h1>
      </header>

      {current.phase === 'error' && (
        <p className={`${NOTICE} text-crowded-deep text-sm whitespace-pre-line`}>{current.message}</p>
      )}

      {diagnosis && (
        /*
          좁은 화면은 지금까지처럼 한 줄로 쌓이고, lg부터 둘로 갈라진다.

            ┌──────────────┬───────────────────┐
            │ 종합 지수     │ Day 1             │
            │ 더 한적한 날짜 │ Day 2             │
            │ (따라다님)    │ Day 3 …           │
            ├──────────────┴───────────────────┤
            │ 돌아가기 · 최종 코스 확인하기 (바닥에 붙어 따라옴) │
            └──────────────────────────────────┘

          왼쪽이 따라다니는(sticky) 것이 요점이다. 장소를 교체하면 총점이 바로 바뀌는데,
          세로 한 줄이면 그 숫자가 화면 위로 사라진 뒤라 <b>무엇이 좋아졌는지 보이지 않는다.</b>
          목록을 훑는 내내 총점과 날짜 대안이 눈에 남아 있어야 교체가 판단이 된다.

          items-start가 있어야 왼쪽 칸이 줄 높이만큼 늘어나지 않고 제 높이로 서서,
          긴 오른쪽 칸 안에서 따라다닐 여지가 생긴다.
        */
        <div className="flex flex-col gap-4.5 lg:grid lg:grid-cols-12 lg:items-start lg:gap-5">
          {/*
            왼쪽 패널.

            top-18 = 공용 헤더(56px) 아래로 한 칸. 헤더에 가려지지 않게 한다.

            <b>화면 높이를 넘지 못하게 묶는다(max-h).</b> 이게 없으면 패널이 화면보다 길어질 때
            아래쪽 날짜들이 화면 밖으로 밀려 영영 보이지 않는다. 넘칠 때 스크롤되는 것은
            날짜 목록뿐이고(min-h-0 + overflow-y-auto), 종합 지수와 버튼은 늘 제자리에 있다.
          */}
          <div className="flex min-w-0 flex-col gap-4.5 lg:sticky lg:top-18 lg:col-span-5 lg:max-h-[calc(100svh-5.5rem)]">
          {/*
            종합 지수. 숫자를 원형 게이지 안에 두면 "100점 만점 중 얼마"라는
            비율이 숫자를 읽기 전에 먼저 보인다.
          */}
          <section
            className={`${CARD_RAISED} flex flex-col items-center gap-4.5 p-5 sm:flex-row sm:flex-wrap sm:items-center sm:gap-x-7 sm:gap-y-4 sm:p-6.5`}
            aria-live="polite"
          >
            {/*
              ■ <b>기준 두 줄이 게이지 위에 선다</b> (2026-09-16, 사용자 결정)

              "언제 기준인가"와 "무엇 대비인가"는 <b>숫자를 읽기 전에</b> 알아야 하는 것이다.
              예전에는 게이지 옆(넓은 화면)·아래(좁은 화면)에 있어서 74라는 숫자를 먼저 읽고
              그 뜻을 나중에 만났다. 위로 올리면 두 줄이 <b>카드 전체의 머리말</b>이 되어
              아래 모든 숫자(게이지·모수·개선폭)에 함께 걸린다.

              <p>⚠️ <b>감싸는 칸을 새로 만들지 않고</b> {@code flex-wrap} + {@code w-full}로 세웠다.
              가로줄에서 폭을 다 쓰는 자식은 자기 줄을 차지한다 — 게이지와 오른쪽 칸의 마크업을
              그대로 두려는 것이다. 줄 간격이 따로 필요해 gap을 x/y로 갈랐다.

              <p>총점 등급 배지와 "· 출처: ⓒ한국관광공사"는 걷었다 (2026-09-15, 사용자 결정).
              등급은 아래 문장("전체적으로 여유로운 코스예요")이 말하고, 출처는 바닥글(Layout)에 있다.
            */}
            <div className="flex w-full flex-col items-center gap-1 sm:items-start">
              <span className="text-hint text-[13px]">
                {formatKoreanDate(plan.startDate)} 기준 예측
              </span>
              {/* 한적도가 무엇을 기준으로 한 값인지 — 문장은 constants/copy 한 곳에만 있다 */}
              <p className="text-hint m-0 text-center text-[12.5px] leading-[1.5] text-pretty sm:text-left">
                {PEAK_BASIS_NOTE}
              </p>
            </div>

            {/*
              총점이 없으면 <b>게이지를 비운다.</b> 0%로 그리면 눈금이 바닥에 붙어
              "최악의 코스"로 읽히는데, 실제로는 매길 수 없었을 뿐이다.
              숫자 자리에는 가운뎃점을 둔다 — 자리를 지켜야 옆 칸이 밀리지 않는다.
            */}
            <div
              className="grid h-27 w-27 flex-none place-items-center rounded-full lg:h-34 lg:w-34"
              style={{
                background:
                  showTotal && diagnosis.totalLevel !== null
                    ? `conic-gradient(${LEVEL_COLOR_VAR[diagnosis.totalLevel]} ${diagnosis.totalQuietness}%, var(--c-line) 0)`
                    : 'var(--c-line)',
              }}
            >
              {/*
                ⚠️ <b>격자가 아니라 세로 flex다</b> (2026-09-03). {@code grid place-items-center}로
                두었더니 두 줄이 <b>원 높이만큼 늘어나</b>(암묵 행이 stretch된다) 숫자는 위쪽 절반의
                가운데, 라벨은 아래쪽 절반의 가운데에 섰다 — 112px 원에서 둘 사이가 30px 벌어지고
                숫자의 중심이 원 중심보다 24px 위에 놓였다. 가운데가 빈 채 숫자만 떠 보인다.

                <p>세로 flex는 <b>둘을 한 덩어리로 묶어</b> 그 덩어리를 가운데 세운다.
                시트·마이페이지의 게이지가 이미 이 방법이다({@code PublicCourseSheet}) —
                같은 값이 화면마다 다른 모양으로 나오면 같은 값으로 읽히지 않는다.

                <p>숫자는 넓은 화면에서 한 칸 키운다. 원이 88 → 112px로 커지는데 글자가 그대로면
                <b>원만 커지고 숫자는 그대로</b>라 헐거워 보인다. 시트가 76px 원에 26px을 쓰므로
                (0.34) 112px에는 40px이 같은 비율이다.
              */}
              <div className="bg-surface flex h-22 w-22 flex-col items-center justify-center gap-0.5 rounded-full lg:h-28 lg:w-28">
                <span
                  className={`font-mono text-[34px] leading-none font-semibold tracking-[-0.02em] lg:text-[40px] ${
                    showTotal ? 'text-fg' : 'text-hint'
                  }`}
                >
                  {showTotal ? diagnosis.totalQuietness : '·'}
                </span>
                <span className="text-hint text-[11.5px] leading-none">한적도</span>
              </div>
            </div>

            <div className="flex min-w-0 flex-1 flex-col items-center gap-2.5 sm:items-start">
              {/*
                총점이 없을 때 "전체적으로 여유로운 코스예요"라고 말하면 <b>거짓말이 된다.</b>
                붐비는 곳이 0곳인 것과 셀 수 있는 곳이 0곳인 것은 다르다.
                무엇을 못 했는지와 그래서 무엇을 할 수 있는지를 함께 말한다.
              */}
              {diagnosis.totalQuietness === null ? (
                <div className="flex flex-col gap-1">
                  <p className="text-fg m-0 text-center text-base leading-[1.5] font-semibold text-pretty sm:text-left">
                    예상 혼잡을 매길 수 있는 장소가 아직 없어요
                  </p>
                  <p className="text-hint m-0 text-center text-[13px] leading-[1.5] text-pretty sm:text-left">
                    음식점·숙박은 예측 대상이 아니에요.
                    <br />
                    관광지를 한 곳 담으면 코스 점수가 나와요.
                  </p>
                </div>
              ) : !showTotal ? (
                /*
                  점수는 있지만 <b>평균이라 부르기엔 근거가 얇다.</b> 관광지 셋 중 하나만
                  진단된 코스에서 그 하나를 "코스 총점"이라 하면 설명할 수 없다.
                  숫자를 감추는 대신 <b>셀 수 있는 것을 그대로 편다</b> — 평균이 아니라
                  사실의 나열이라 근거가 얇아도 정직하다.
                */
                <div className="flex flex-col gap-1">
                  <p className="text-fg m-0 text-center text-base leading-[1.5] font-semibold text-pretty sm:text-left">
                    {summaryLine}
                  </p>
                  <p className="text-hint m-0 text-center text-[13px] leading-[1.5] text-pretty sm:text-left">
                    관광지 {diagnosis.forecastTargetCount}곳 중 {diagnosis.diagnosedCount}곳만
                    예측 자료가 있어, 코스 점수는 아직 매기지 않았어요.
                  </p>
                </div>
              ) : (
                <div className="flex flex-col gap-1">
                  <p className="text-fg m-0 text-center text-base leading-[1.5] font-semibold text-pretty sm:text-left">
                    {crowdedCount > 0
                      ? `${crowdedCount}곳이 붐빌 것으로 보여요`
                      : '전체적으로 여유로운 코스예요'}
                  </p>
                  {/* 모수를 함께 밝힌다. 점수 하나만 두면 몇 곳을 근거로 한 값인지 알 수 없다 */}
                  <p className="text-hint m-0 text-center text-[13px] leading-[1.5] text-pretty sm:text-left">
                    관광지 {diagnosis.forecastTargetCount}곳 중 {diagnosis.diagnosedCount}곳의
                    예측 자료 기준
                  </p>
                </div>
              )}

              {improvement !== 0 && baselineTotal !== null && (
                <p className="m-0 text-center text-[13px] sm:text-left">
                  원안 {baselineTotal} → 지금{' '}
                  {/*
                    ⚠️ <b>분모가 달라졌으면 개선폭을 둘로 쪼개 적는다</b> (2026-09-16).

                    "(+4 +10)" — 앞은 <b>원래 한적도가 있던 자리들</b>로 잰 실제 개선이고,
                    뒤는 예상 혼잡 자료가 없는 칸이 분모에서 빠져 올라 보이는 몫이다. 둘을 더하면
                    괄호 앞의 총점 변화가 된다.

                    <p>색은 앞엣것에만 준다. 뒤엣것은 잰 값이 아니라 분모가 달라져 생긴 차이라
                    회색으로 둔다 — 초록으로 칠하면 잰 적 없는 개선을 축하하게 된다.

                    <p>쪼갤 수 없을 때(재진단이 아직 안 왔거나 자리가 모자랄 때)는 한 덩어리로 적되
                    색만 물린다. 숫자를 감추지는 않는다 — 이 화면은 바꿔 보며 결과를 확인하는 자리라
                    값이 사라지면 방금 누른 것이 어떻게 됐는지 알 수 없다.
                  */}
                  {split !== null ? (
                    <>
                      <strong className="text-fg">{total}</strong>{' '}
                      <span className="text-hint">(</span>
                      <strong className={split.scored > 0 ? 'text-quiet-deep' : 'text-hint'}>
                        {signed(split.scored)}
                      </strong>{' '}
                      <span className="text-hint">{signed(split.dropped)})</span>
                    </>
                  ) : (
                    <strong
                      className={
                        improvement > 0 && !denominatorChanged ? 'text-quiet-deep' : 'text-hint'
                      }
                    >
                      {total}
                      {improvement > 0 ? ` (+${improvement})` : ` (${improvement})`}
                    </strong>
                  )}
                </p>
              )}
              {dateMoved && state.baseline && (
                <p className="m-0 text-center text-[13px] sm:text-left">
                  날짜 {formatKoreanDate(state.baseline.plan.startDate)} →{' '}
                  <strong className="text-brand-deep">
                    {formatKoreanDate(plan.startDate)}
                  </strong>
                </p>
              )}

              {/* 숫자 요약. 총점 하나만으로는 "어디를 손봐야 하는지"가 안 보인다. */}
              <div className="mt-0.5 flex w-full gap-2">
                {[
                  { label: '전체 장소', value: `${diagnosis.slots.length}곳`, tone: 'text-fg' },
                  { label: '한적한 곳', value: `${quietCount}곳`, tone: 'text-quiet-deep' },
                  {
                    label: '붐비는 곳',
                    value: `${crowdedCount}곳`,
                    tone: crowdedCount > 0 ? 'text-crowded-deep' : 'text-hint',
                  },
                ].map((stat) => (
                  <div
                    key={stat.label}
                    className="bg-bg rounded-ui flex flex-1 flex-col gap-0.5 px-3 py-2.5"
                  >
                    <span className="text-hint text-[11.5px]">{stat.label}</span>
                    <span className={`font-mono text-base font-semibold ${stat.tone}`}>
                      {stat.value}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* refreshing이라야 뜬다. loading일 때는 이 블록 자체가 화면에 없다 */}
            {current.phase === 'refreshing' && (
              <p className="text-hint text-xs">다시 계산 중…</p>
            )}
          </section>

          {/*
            넓은 화면의 다음 단계 버튼. <b>종합 지수 바로 아래</b>에 둔다.

            앞서 날짜 카드 밑에 있었는데, 그 자리에서는 "날짜를 확정하는 버튼"으로 읽혔다.
            실제로는 날짜 이동과 장소 교체를 <b>둘 다 반영한 결과</b>로 넘어가는 버튼이다.
            바로 위 종합 지수가 그 둘을 합친 값이므로, 거기에 붙여야 무엇을 확정하는지가 맞는다.
          */}
          <div className="hidden flex-none lg:block">{stepActions}</div>

          {/* 회피 경로 ①: 장소는 그대로 두고 날짜를 옮긴다 */}
          {/* lg:min-h-0 — flex 자식은 이게 없으면 내용보다 작아지지 않아 스크롤이 걸리지 않는다 */}
          <section
            className={`${CARD_RAISED} flex flex-col gap-3.5 p-4.5 lg:min-h-0 lg:overflow-y-auto`}
          >
            {/*
              ■ 두 회피 경로가 같은 모양으로 선다 (TIME OFF · PLACE OFF)

                날  더 여유로운 날 발견하기
                곳  새로운 곳 발견하기

              둘 다 <b>"발견하기"</b>로 끝난다 (2026-08-30). "둘러보기"였다가 되돌린 것이고,
              같은 자리에 나란히 서는 두 경로라 <b>모양이 갈리면 형제로 안 읽힌다.</b>

              ⚠️ <b>갈리는 것은 동사가 아니라 꾸밈말이다.</b> 날짜는 "더 여유로운"이고
              장소는 "새로운"이다. 이 비대칭에는 근거가 있다.

              <p>날짜 쪽은 앞뒤 7일을 전부 계산해 내려주므로 <b>더 여유로운 날이 있으면
              실제로 있다</b>고 말할 수 있다. "더 좋은"이 아니라 "더 여유로운"인 것은
              한 걸음 더 정확해서다 — 우리가 실제로 재는 것은 <b>그 날의 한적도 하나</b>이고,
              날씨도 축제도 보지 않는다. "좋은 날"은 재지 않은 것까지 약속하는 말이다.

              <p>반면 장소 대안에는 지금보다 한적하지 않은 후보도 섞여 나온다(추천도에
              동선 근접도가 들어가서 가까운 곳이 위로 올라오기도 한다). 그래서 장소 쪽은
              <b>"더 여유로운"조차 쓸 수 없다</b> — 열었을 때 약속이 지켜지지 않는 자리가
              생긴다. "새로운"은 그 자리에서도 참이다: 지금 담긴 곳이 아니라는 뜻일 뿐,
              더 낫다는 약속이 아니다.

              <p>얼마나 나은지는 <b>약속이 아니라 그 화면에서</b> 말한다. 대안 카드마다
              구간 문구와 개선폭("한적도 +27")이 붙어 있다 — 이 카드의 날짜 대안과
              <b>같은 이름의 수</b>다.

              "더 한적한 날짜"는 <b>지표 이름</b>이지 사용자가 할 일이 아니었다. 이름을
              행동으로 바꾸면 두 경로가 한 짝으로 읽히고, 서비스가 파는 것이
              "혼잡도를 알려주는 일"이 아니라 <b>더 나은 선택지를 찾아 주는 일</b>임이
              화면에서 드러난다.

              부제의 "OO는 그대로"가 핵심이다. 사용자가 짠 계획을 무르라는 말이 아니라
              <b>그대로 둔 채</b> 한 가지만 옮기면 된다는 뜻이다. 홈의 두 진입 카드도
              같은 문형으로 말한다.
            */}
            {/*
              ■ 기능 이름을 화면에 세운다 — 이 화면에 <b>둘이 나란히</b> 있어야 뜻이 산다

              PEAKOFF에서 갈라진 두 회피 경로다. TIME OFF는 날짜를 옮기고,
              PLACE OFF는 장소를 바꾼다. 접수 때 낸 서비스 개요가 약속한
              "두 가지 회피 경로"가 이 화면 한 장으로 증명된다.

              ⚠️ <b>하나만 두면 안 된다.</b> 한때 대안 시트에만 "PLACE OFF"가 있었는데,
              한 번도 소개된 적 없는 말이 시트 안에서 혼자 튀어나와 그냥 떠 있었다.
              이름은 짝이 있어야 서로를 설명한다 — 여기 둘이 함께 서면
              "날짜로 피하는 길과 장소로 피하는 길이 있구나"가 저절로 읽힌다.

              ⚠️ <b>홈에는 붙이지 않는다.</b> 처음 온 사람이 서는 자리라 내부 용어를 두면
              진입 문턱만 올라간다. FULL PEAKOFF(설문)를 화면에 세우지 않은 이유도 같다 —
              그쪽은 진입점 하나지 회피 경로의 짝이 아니다.
            */}
            <span className="text-brand-deep text-[12px] font-semibold tracking-[0.04em]">
              TIME OFF
            </span>
            <div className="-mt-2 flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-fg text-[15px] font-semibold">더 여유로운 날 발견하기</h2>

              {/*
                좁은 화면에서만 접었다 펼친다.

                날짜 후보가 최대 열몇 줄이라 좁은 화면에서는 이 카드 하나가 화면을 다 먹고,
                정작 아래 일자별 목록까지 내려가는 데만 한참 걸렸다.

                넓은 화면에는 이 버튼이 없다. 거기서는 왼쪽 패널이 화면 높이에 묶여 있어
                길어져도 카드 안에서만 스크롤되므로, 접을 이유가 없다.
              */}
              {toggleableDates ? (
                <button
                  type="button"
                  className="press text-brand-deep hover:text-brand -mr-1 cursor-pointer bg-transparent px-1 py-0.5 text-[12.5px] font-semibold lg:hidden"
                  aria-expanded={datesOpen}
                  aria-controls="date-alternatives"
                  onClick={() => setDatesOpen((open) => !open)}
                >
                  {datesOpen ? '접기' : '날짜 비교'}
                </button>
              ) : null}

              {/*
                ⚠️ {@code ml-auto}는 <b>줄이 넘칠 때를 위한 것</b>이다 (2026-08-30).

                제목이 "더 좋은 날"에서 "더 여유로운 날"로 길어지며 30px을 더 먹었다.
                1024px 근처에서는 이 카드 안쪽이 352px뿐이라 제목(166px)과 이 안내(200px)가
                한 줄에 못 들어가고 <b>이 줄만 아래로 접힌다.</b>

                그때 {@code justify-between}은 혼자 남은 항목을 <b>왼쪽</b>으로 보낸다 —
                제목 바로 밑에 붙어 부제처럼 읽힌다. 이건 부제가 아니라 계산 범위를 밝히는
                주석이라, 접히더라도 오른쪽 끝에 남아야 제목과 층이 갈린다.
                한 줄에 들어갈 때는 아무 일도 하지 않는다.
              */}
              <span className="text-hint ml-auto hidden text-[12.5px] lg:inline">
                같은 코스를 앞뒤 3일로 계산했어요
              </span>
            </div>

            {/*
              부제("일정은 그대로, 더 여유로운 날을 찾아드려요")를 걷어냈다.
              제목과 그 아래 날짜 목록이 이미 같은 말을 하고 있어서, 한 줄이 더 있으면
              <b>읽을 것만 늘고 알게 되는 것은 없다.</b>
            */}

            {!dates && <p className="text-[13px]">날짜 정보를 불러오지 못했어요.</p>}
            {/*
              이 안내가 목록을 대신하지 않는다. 더 나은 날이 없어도 <b>되돌아갈 줄</b>은
              보여야 하고, "왜 없는지"는 옆에 늘어선 점수들이 스스로 말한다.
            */}
            {/*
              문구를 화면에서 짓지 않고 서버가 준 문장을 그대로 쓴다. 판단(어느 상태인가)과
              그 판단을 설명하는 말이 갈라지면 기준이 바뀔 때 한쪽만 고쳐진다.
              옮기라고 권하는 상태(RECOMMENDED)일 때는 아래 요약 줄이 개선폭을 말하므로 겹치지 않게 뺀다.
            */}
            {dates && dates.status !== 'RECOMMENDED' && (
              <p className="text-[13px]">{dates.statusMessage}</p>
            )}

            {/*
              접었을 때도 <b>결론 한 줄</b>은 남긴다. 목록만 통째로 감추면 "여기에 무엇이
              들어 있는지" 알 수 없어, 펼쳐볼 이유가 생기지 않는다. 날짜 회피는 이 서비스의
              두 경로 중 하나라 접혀서 묻히면 안 된다.
            */}
            {/*
              회백 바탕을 깐다. 이 줄은 <b>목록을 대신해 서 있는 결론</b>인데, 흰 카드 위에
              맨 글자로 두면 위쪽 안내문과 같은 무게로 읽혀 그냥 지나친다.
              면을 깔면 "접힌 것이 여기 요약돼 있다"가 눈에 들어온다.

              같은 카드 안의 다른 회백 면(주간 예보 패널·홈의 목록 패널)과 같은 토큰이다 —
              한 박스 안에서 한 단계 들어간 면은 늘 같은 색이어야 층위가 읽힌다.
            */}
            {toggleableDates && !datesOpen && bestDate && (
              <p className="bg-bg rounded-ui m-0 px-3.5 py-2.5 text-[13px] leading-[1.55] lg:hidden">
                {formatCompactDate(bestDate.date)} {formatWeekday(bestDate.date)}로 옮기면{' '}
                <strong className="text-quiet-deep">한적도 +{bestDate.improvement}</strong>
              </p>
            )}

            {dates && (
              <>
                {/*
                  hidden은 좁은 화면에서 접혔을 때만이다. lg:flex가 미디어 쿼리 안에 있어
                  넓은 화면에서는 접힘 상태와 무관하게 항상 펼쳐진다.
                */}
                <ul
                  id="date-alternatives"
                  className={`flex-col gap-2 lg:flex ${datesOpen ? 'flex' : 'hidden'}`}
                >
                  {dateRows.map((row) => (
                    <li
                      key={row.date}
                      className={`rounded-ui flex items-center gap-3 border px-3.5 py-3 ${
                        row.current
                          ? 'border-quiet-soft bg-quiet-tint/50'
                          : row.selectable
                            ? 'border-line bg-bg'
                            : /* 지난 날짜. 자리는 지키되 뒤로 물린다 */
                              'border-line/50 bg-bg/50 opacity-60'
                      }`}
                    >
                      {/*
                        날짜·증감·막대를 <b>줄어들 수 있는 한 칸</b>에 묶는다.

                        이 셋을 각각 고정폭으로 늘어놓았더니 390px에서 가로로 넘쳤다.
                        고정폭 칸만 늘어선 줄에는 남는 공간을 흡수할 곳이 없어서,
                        화면이 좁아지면 넘치는 것 말고 갈 데가 없다.
                      */}
                      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                          <span className="text-fg font-mono text-[13.5px] font-medium">
                            {formatCompactDate(row.date)}
                          </span>
                          <span className="text-hint text-[11.5px]">
                            {formatWeekday(row.date)}
                          </span>
                          {/*
                            원안과 적용됨은 서로 다른 것이다. 날짜를 옮기면 두 표시가
                            다른 줄에 붙고, 되돌리면 한 줄에 겹친다. 겹칠 때 둘 다
                            적으면 장황해서 "원안 · 적용됨"으로 합쳐 보인다.
                          */}
                          {row.base && (
                            <span className="bg-line/70 text-muted rounded-full px-1.5 py-0.5 text-[10.5px] font-semibold">
                              원안
                            </span>
                          )}
                          {row.current && (
                            <span className="bg-quiet-soft/50 text-quiet-deep rounded-full px-1.5 py-0.5 text-[10.5px] font-semibold">
                              적용됨
                            </span>
                          )}
                          {/* 원안 대비 증감. 0이면(=원안 줄) 적을 것이 없고, 자료가 없으면 잴 수 없다 */}
                          {row.improvement !== null && row.improvement !== 0 && (
                            <span
                              className={`text-[11.5px] font-semibold ${
                                row.improvement > 0 ? 'text-quiet-deep' : 'text-crowded-deep'
                              }`}
                            >
                              {row.improvement > 0 ? `+${row.improvement}` : row.improvement}
                            </span>
                          )}
                        </div>

                        {/*
                          막대는 점수를 눈으로 비교하는 장치다. 숫자만 있으면 줄마다 다시 읽어야 한다.
                          자료가 없는 날은 빈 홈으로 남긴다 — 0%짜리 막대를 그리면 "가장 붐빔"으로 읽힌다.
                        */}
                        <div className="bg-line h-2 overflow-hidden rounded-full">
                          {row.quietness !== null && row.level !== null && (
                            <div
                              className={`h-full rounded-full ${LEVEL_SOLID[row.level]}`}
                              style={{ width: `${row.quietness}%` }}
                            />
                          )}
                        </div>
                      </div>

                      <span
                        className={`w-8 flex-none text-right font-mono text-[14.5px] font-semibold ${
                          row.current ? 'text-fg' : ''
                        }`}
                        // 자료가 없는 날은 이유를 손끝에 남긴다. 회색 줄만 보면 왜인지 알 수 없다.
                        title={row.gapMessage ?? undefined}
                      >
                        {/* 빈칸이 아니라 가운뎃점을 둔다. 자리를 지켜야 표의 열이 흔들리지 않는다 */}
                        {row.quietness ?? '·'}
                      </span>

                      {/*
                        누르면 코스 전체가 그 날짜로 옮겨진다. 장소는 그대로 둔다.

                        원안 줄의 문구만 <b>되돌리기</b>다. 하는 일은 같지만 사용자가
                        읽는 뜻이 다르다 — "다른 날로 옮긴다"와 "원래대로 돌린다"는
                        같은 버튼이어도 결심의 무게가 다르다.
                      */}
                      {row.current ? (
                        <span className="text-quiet-deep bg-quiet-tint rounded-chip h-9 flex-none px-3 text-center text-[12.5px] leading-9 font-semibold whitespace-nowrap">
                          적용 중
                        </span>
                      ) : !row.selectable ? (
                        /*
                          고를 수 없는 날. <b>이유가 둘인데 한 가지 말만 하고 있었다.</b>

                          지난 날짜와 "예측이 아직 안 나온 날"이 서버에서 똑같이
                          selectable=false로 오는데, 화면이 둘 다 "지난 날"이라고 적었다.
                          그래서 다음 달 날짜를 보는데 지났다는 말이 붙었다.

                          하나는 지나갔고 하나는 <b>기다리면 생긴다.</b> 같은 말로 뭉개면
                          사용자가 나중에 다시 와 볼 이유를 잃는다.
                        */
                        <span className="text-hint bg-line/50 rounded-chip h-9 flex-none px-3 text-center text-[12.5px] leading-9 font-medium whitespace-nowrap">
                          {row.date < todayDate ? '지난 날' : '예측 전'}
                        </span>
                      ) : (
                        <button
                          type="button"
                          className={`rounded-chip h-9 flex-none cursor-pointer px-3.5 text-[12.5px] font-semibold whitespace-nowrap press ${
                            row.base
                              ? 'border-line bg-surface text-fg hover:bg-bg border'
                              : 'bg-fg hover:bg-fg/85 text-white'
                          }`}
                          onClick={() => applyDate(row.date, row.base === true)}
                        >
                          {row.base ? '되돌리기' : '이 날짜로'}
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
                {/* 목록과 함께 접힌다. 목록이 안 보이는데 사용법만 남아 있으면 뜬금없다 */}
                <p
                  className={`text-hint m-0 text-[12.5px] lg:block ${
                    datesOpen ? 'block' : 'hidden'
                  }`}
                >
                  날짜를 누르면 장소는 그대로 두고 코스 전체가 그 날로 옮겨져요.
                </p>
              </>
            )}
          </section>
          </div>

          {/* 회피 경로 ②: 날짜는 그대로 두고 붐비는 장소를 바꾼다 */}
          <div className="flex min-w-0 flex-col gap-4.5 lg:col-span-7">
            {/*
              코스 전체를 한눈에.

              마커 색이 <b>한적도 등급</b>이다. 목록은 위에서 아래로 하나씩 읽어야 하지만,
              지도는 "이 근처가 통째로 붐빈다"를 한 번에 보여준다 — 어느 장소를 바꿀지
              고를 때 목록만으로는 안 나오는 판단이다.

              편집 화면 지도와 같은 컴포넌트지만 거기엔 등급을 넘기지 않는다.
              첫 코스에는 점수를 노출하지 않기로 했기 때문이다.
            */}
            <section className={`${CARD_RAISED} flex flex-col gap-3 p-4.5`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-fg text-[15px] font-semibold">코스 지도</h2>
                {/*
                  하루짜리 일정에는 고를 것이 없다. 탭이 하나뿐이면 누를 수 있다는
                  신호만 주고 아무것도 바뀌지 않아 오히려 헷갈린다.
                */}
                {diagnosis.days > 1 ? (
                  <div className="flex gap-1.5" role="group" aria-label="지도에 표시할 일차">
                    {Array.from({ length: diagnosis.days }, (_, index) => index + 1).map(
                      (day) => (
                        <button
                          key={day}
                          type="button"
                          className={`rounded-chip h-8 cursor-pointer px-3 text-[12.5px] font-semibold whitespace-nowrap press ${
                            day === safeDay ? 'bg-fg text-white' : 'bg-bg text-hint hover:text-fg'
                          }`}
                          aria-pressed={day === safeDay}
                          onClick={() => setMapDay(day)}
                        >
                          Day {day}
                        </button>
                      ),
                    )}
                  </div>
                ) : (
                  <span className="text-hint text-[12.5px]">마커 색이 예상 혼잡도예요</span>
                )}
              </div>

              {/* 읽기 전용. onSelect를 넘기지 않으면 마커를 누를 수 없다 */}
              <CourseMap
                places={mapPlaces}
                routes={mapRoutes}
                levels={mapLevels}
                className="lg:h-[340px]"
              />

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
                {diagnosis.days > 1 && (
                  <span className="text-hint text-[12px]">
                    마커 번호는 “일차-순서”예요
                  </span>
                )}
              </div>
            </section>

          {/*
            PLACE OFF 이름표. 위 날짜 카드의 TIME OFF와 <b>짝</b>이다 —
            둘이 한 화면에 있어야 이름이 서로를 설명한다(그쪽 주석 참고).

            부제를 날짜 쪽과 <b>같은 문형</b>으로 둔다. "OO는 그대로, 더 여유로운 XX를"이
            홈 진입 카드에서 시작해 여기 두 경로까지 이어지는 한 줄기다.
          */}
          {/*
            이름표 줄에 "코스 끝으로"를 얹는다. 줄을 따로 두면 카드가 그만큼 아래로 밀린다.
            "코스 처음으로"의 도착점(course-top)도 이 줄이 맡는다 — 빈 div로 따로 두면 부모 gap이 두 번 들어가
            이름표와 Day 1 사이가 36px로 벌어졌다. 모바일은 이름표가 목록의 머리라 한 번 더 붙인다(12px).
          */}
          <div
            id="course-top"
            className="-mb-1.5 flex scroll-mt-20 items-end justify-between gap-3 px-0.5 sm:mb-0"
          >
            <div className="flex min-w-0 flex-col gap-0.75">
              <span className="text-brand-deep text-[12px] font-semibold tracking-[0.04em]">
                PLACE OFF
              </span>
              <p className="text-muted m-0 text-[12.5px] leading-[1.6] text-pretty">
                계획은 그대로, 그날 평소보다 한적할 여행지를 찾아드려요.
              </p>
            </div>
            <ListEdgeJump targetId="course-bottom" direction="down" label="코스" />
          </div>

          {/*
            긴 목록의 양 끝을 잇는 두 자리. 코스가 3박 4일이면 카드가 열몇 장이라
            아래를 보다가 위 요약으로 돌아가려면 그만큼을 손으로 되짚어야 했다.

            ⚠️ 화면 구석에 <b>떠 있는 버튼을 쓰지 않는다.</b> position: fixed로 바닥에 붙인
            것이 크롬 안드로이드 도구막대 뒤로 숨는 문제를 겪고 하단 이동 막대를 걷어냈다
            (CLAUDE.md 모바일 규칙). 같은 함정을 다시 팔 이유가 없다.
          */}
          {Array.from({ length: diagnosis.days }, (_, index) => index + 1).map((day) => {
            const daySlots = diagnosis.slots.filter((slot) => slot.day === day)
            if (daySlots.length === 0) {
              return null
            }
            /*
              하루 평균은 숫자만 보여주고 등급 색을 입히지 않는다.

              색을 넣으려면 "몇 점부터 한적인가"를 여기서 판단해야 하는데,
              그 임계값은 서버(CongestionLevel)에만 있어야 한다. 화면에도 적어두면
              분석 결과로 기준이 바뀔 때 한쪽만 고쳐져 두 값이 어긋난다.
            */
            // 진단된 칸만 평균에 넣는다. 음식점을 0으로 세면 밥집을 넣을수록 그 날이 붐벼 보인다.
            const scoredDaySlots = daySlots.filter((slot) => slot.quietness !== null)
            const dayAverage =
              scoredDaySlots.length === 0
                ? null
                : Math.round(
                    scoredDaySlots.reduce((sum, slot) => sum + (slot.quietness ?? 0), 0) /
                      scoredDaySlots.length,
                  )

            return (
              <section key={day} className="flex flex-col gap-2.5">
                <div className="flex items-baseline gap-2.5 px-0.5">
                  <h2 className="text-fg text-[15px] font-bold tracking-tight">Day {day}</h2>
                  <span className="text-hint text-[12.5px]">
                    {formatKoreanDate(daySlots[0].visitDate)} · {daySlots.length}곳
                  </span>
                  <span className="bg-line h-px flex-1" aria-hidden="true" />
                  <span className="bg-bg text-fg rounded-full px-2.5 py-1 font-mono text-xs font-semibold">
                    평균 {dayAverage}
                  </span>
                </div>

                <ol className="flex flex-col gap-2.5">
                  {daySlots.map((slot, index) => {
                    /*
                     * 점수를 지역 상수로 꺼내 쓴다.
                     *
                     * slot.quietness를 그대로 조건에 쓰면 <b>아래 onClick 안에서 좁히기가 풀린다</b> —
                     * 타입스크립트는 객체 속성의 좁히기를 클로저 안까지 유지하지 않는다.
                     * 나중에 실행될 때 값이 바뀌어 있을 수 있어서다. 지역 상수는 그 걱정이 없다.
                     */
                    const quietness = slot.quietness
                    const level = slot.level

                    return (
                    <li
                      /*
                        key = 장소 id · 일차 · 같은 날 같은 장소 중 몇 번째(cardKeyOf). 옮기기·맞바꾸기·교체로 <b>이 날에 다른 장소가 오면</b>
                        카드가 새로 붙으면서 .pk-card-in이 한 번 돈다 — 무엇이 바뀌었는지 눈이 따라간다. 떠나는 카드는 그 전에
                        .pk-card-out으로 흐려진다(leaveThen). 길이는 CARD_MOTION_MS 하나. 줄인 동작 설정에서는 둘 다 없다.
                      */
                      key={cardKeyOf(slot.day, slot.order, slot.place.id)}
                      className="flex items-start gap-2.5 sm:items-center"
                    >
                      {/*
                        방문 순서. <b>카드 밖 왼쪽</b>에 세운다.

                        사진 위에 얹어 봤더니 두 가지가 걸렸다 — 사진이 밝으면 읽기 어렵고,
                        오른쪽 아래 한적도 배지와 같은 사진 위에서 색 신호가 둘이 되어
                        어느 쪽을 읽어야 할지 흔들렸다.

                        밖으로 빼면 번호들이 세로로 한 줄에 서서 <b>목록의 눈금</b>처럼 읽힌다.

                        색은 등급색이 아니라 <b>브랜드색 하나로 통일</b>한다. 이 번호는 순서를
                        가리키는 눈금이지 혼잡을 알리는 신호가 아니다. 등급을 여기서도 색으로
                        말하면 한 카드 안에 같은 뜻의 색 신호가 둘(번호·배지)이 되어,
                        어느 쪽을 읽어야 할지 흔들린다. 혼잡은 배지와 막대가 맡는다.

                        밝은 틸 위에는 흰 글자가 2.2:1로 안 보인다. 잉크(text-fg)를 얹는다.
                      */}
                      {/*
                        번호와 그 아래로 이어지는 선. 둘이 합쳐 <b>타임라인</b>이 된다.

                        self-stretch로 이 열을 카드 높이만큼 늘리고, 선은 절대 배치로
                        카드 아래(-bottom-2.5 = 목록 간격 10px)까지 내려 다음 번호에 닿게 한다.
                        간격만큼 내리지 않으면 카드 사이에서 선이 끊겨 보인다.

                        마지막 칸에는 선을 두지 않는다 — 이어질 것이 없는데 선이 남으면
                        아래에 무언가 더 있는 것처럼 읽힌다.
                      */}
                      <div className="relative flex-none self-stretch">
                        <span className="bg-surface border-brand text-fg mt-1 grid h-7 w-7 place-items-center rounded-full border-2 font-mono text-[13px] font-semibold sm:mt-0">
                          {slot.order}
                        </span>
                        {index < daySlots.length - 1 && (
                          <span
                            className="bg-line absolute top-9 -bottom-2.5 left-1/2 w-px -translate-x-1/2 sm:top-8"
                            aria-hidden="true"
                          />
                        )}
                      </div>

                      {/*
                        overflow-hidden: 배너 사진이 카드의 둥근 위 모서리에 맞춰 잘린다. 넓은 화면은 사진이 제 모서리를 가진 썸네일이라
                        풀어 둔다(sm:overflow-visible) — 이름 옆 느낌표의 쪽지가 위로 펴질 때 카드 윗변에 잘리지 않게.
                        좁은 화면에서는 사진이 카드 폭을 가로지르므로 안쪽 여백을 카드가 아니라
                        각 줄이 갖는다. 넓은 화면에서는 예전처럼 한 줄짜리 카드다.
                      */}
                      <div
                        style={{ '--card-motion': `${CARD_MOTION_MS}ms` } as React.CSSProperties}
                        className={`${CARD} ${leaving.has(cardKeyOf(slot.day, slot.order, slot.place.id)) ? 'pk-card-out' : 'pk-card-in'} flex min-w-0 flex-1 flex-col overflow-hidden sm:flex-row sm:flex-wrap sm:overflow-visible sm:items-stretch sm:gap-x-4 sm:gap-y-3 sm:px-4.5 sm:py-2.5`}
                      >
                      {/*
                        사진과 그 위에 얹히는 두 표시.

                        좁은 화면에서는 사진이 배너이고 순서 칩과 한적도 배지가 그 위에 뜬다.
                        넓은 화면에서는 sm:contents로 이 상자를 layout에서 없애 셋이 카드의
                        직접 자식이 되고, order로 한 줄에 늘어선다 — 사진을 두 개 두지 않으려는 배치다.
                      */}
                      <div className="relative sm:contents">
                        <PlaceThumbnail
                          imageUrl={slot.place.imageUrl}
                          size="banner"
                          className="sm:order-1 sm:mt-2 sm:self-start"
                        />

                        {/*
                          그 날 몇 번째로 가는 자리인가. 사진 위에 얹으므로 흐린 검정 바탕에
                          흰 글자를 둔다 — 사진이 밝든 어둡든 읽혀야 한다.
                          넓은 화면에서는 예전처럼 등급색 동그라미로 돌아간다.
                        */}
                        {/*
                          한적도 배지. 사진 오른쪽 아래에 얹는다 — 사진과 점수가 한눈에 짝지어진다.
                          진단되지 않은 칸은 배지 대신 사유를 적는다. 배지 자리를 비워두면
                          "아직 불러오는 중"으로 읽히고, 아무 등급이나 넣으면 거짓말이 된다.
                        */}
                        {slot.level !== null && slot.levelLabel !== null && (
                          <span className="absolute right-3 bottom-3 sm:hidden">
                            <CongestionBadge
                              level={slot.level}
                              label={slot.levelLabel}
                              quietness={slot.quietness ?? undefined}
                              size="sm"
                            />
                          </span>
                        )}
                      </div>

                      {/*
                        이름과 분류. 넓은 화면에서는 가운데 열이 되어 남는 폭을 가진다.

                        아래 여백은 오른쪽 행동 자리가 갖는다(pb-4). 진단 여부와 상관없이
                        그 자리에 늘 버튼이 서므로 한 곳에서만 여백을 준다.
                      */}
                      <div className="flex min-w-0 flex-col gap-0.5 px-4 pt-2 sm:order-2 sm:min-h-20 sm:flex-1 sm:justify-center sm:px-0 sm:pt-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="text-fg m-0 text-[17px] font-bold tracking-[-0.01em] sm:text-base sm:font-semibold">
                            {slot.place.name}
                          </p>
                          {/*
                            성수기에 크게 붐비는 곳이라는 표시 (2026-09-16 → 2026-09-17 느낌표로).
                            이름 옆 동그라미 느낌표를 짚거나 누르면 서버 문구("성수기에는 크게 붐비는 곳")가 쪽지로 뜬다 —
                            여행 카드의 HintDot 그대로. 글자로 두면 카드마다 한 줄을 먹는데 한 번 읽으면 그만인 말이다.
                            붙일지·문장은 서버(PeakSeasonNotice)가 정하고 배지·점수·색은 그대로다.
                            색은 브랜드 틸(info) — 경고가 아니라 이 장소의 성질이라 앰버·붉은색이 아니다. 쪽지는 위로 편다:
                            아래에는 분류·상세보기가 바로 붙어 있어 아래로 펴면 덮는다.
                          */}
                          {slot.peakSeasonNote && <HintDot label={slot.peakSeasonNote} tone="info" side="top" />}
                          {isSwapped(slot.day, slot.order, slot.place.id) && (
                            <span className="bg-brand-tint text-brand-deep rounded-full px-2 py-0.5 text-[11px] font-semibold">
                              교체함
                            </span>
                          )}
                        </div>
                        {/*
                          분류와 "상세보기"가 <b>한 줄</b>에 선다. 버튼을 아래 줄로 내리면
                          카드가 그만큼 길어지는데, 담긴 곳이 5~8곳이면 그것만으로 스크롤이
                          늘어난다. 분류는 짧은 낱말이라 옆자리가 남는다.
                        */}
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                          <p className="text-hint m-0 text-[12.5px]">{slot.place.categoryName}</p>
                          <span className="text-line text-[11px]" aria-hidden="true">·</span>
                          <button
                            type="button"
                            className="press text-brand-deep hover:text-brand -mx-1 cursor-pointer rounded-chip bg-transparent px-1 py-0.5 text-[12px] font-semibold"
                            onClick={() => setDetail(slot)}
                            aria-label={`${slot.place.name} 상세보기`}
                          >
                            상세보기
                          </button>
                        </div>

                        {/*
                          진단하지 못한 이유. <b>서버가 문구를 줄 때만</b> 그린다.

                          gap이 아니라 gapMessage가 있는지로 가르는 것이 핵심이다. 음식점·숙박은
                          gap은 있어도 문구가 null로 온다 — 애초에 예측 대상이 아닌 것을 "없다"고
                          알리는 것은 정보가 아니고, 코스에 밥집이 서넛만 있어도 이 줄이 화면을
                          채워 정작 읽어야 할 점수들이 그 사이에 묻힌다.

                          반대로 관광지인데 자료가 없으면 반드시 말한다. 같은 왕릉인데 어떤 곳은
                          점수가 뜨고 어떤 곳은 아무것도 없으면, 사용자는 담는 방법을 잘못 알았다고
                          생각하며 자기 탓을 찾는다.

                          <b>회색으로 조용히 둔다.</b> 경고색을 쓰면 "문제가 생겼다"로 읽히는데,
                          이건 잘못된 상태가 아니라 우리가 아직 매기지 못한 자리일 뿐이다.
                        */}
                        {/*
                          바꾼 자리가 점수 없는 곳이면 <b>어디서 골랐는지</b>를 밝히던 자리다 (2026-09-15).

                          ⚠️ <b>발견 카드로 바꾼 자리는 그 말을 걷었다</b> (2026-09-16). "이런 곳도 있어요에서
                          발견한 곳" → "새로 발견한 곳"으로 줄이다가, 결국 사용자가 이 칸에서 알아야 할 것은
                          <b>예상 혼잡을 매기지 못했다</b>는 사실 하나뿐이라는 결론이 났다. 어디서 골랐는지는
                          방금 자기가 누른 것이라 이미 안다. 그래서 서버가 주는 사유 문구를 그대로 쓴다 —
                          같은 사실을 화면마다 다른 말로 적지 않는다.

                          <p>근처 목록(밥집)은 남겨 둔다. 그쪽은 <b>서버가 침묵하는</b> 분류(예측 대상이 아님)라
                          아무 말도 서지 않는데, 방금 바꾼 자리가 조용히 비면 무슨 일이 일어난 것인지 알 수 없다.
                        */}
                        {/*
                          아래 두 줄(자료 없음 안내 · 성수기/제안 메타 줄)은 한 카드에 하나만 선다 — 앞은 진단 안 된 칸, 뒤는 진단된 칸.
                          <b>자리를 미리 비워 두지 않는다</b>(2026-09-17 사용자 결정). 한때 모든 카드에 한 줄(28px)을 잡아 접힌 높이를 맞췄는데,
                          제안이 없는 카드에 빈 줄이 남아 버튼이 떠 보였다. 없으면 아래 요소(버튼)가 그대로 당겨 올라온다 — 높이가 조금 달라도 빈칸보다 낫다.

                          넓은 화면은 가운데 열에 <b>최소 높이(sm:min-h-20 = 80px = 오른쪽 열 높이)</b>를 주고 세로 가운데로 모은다 — 빈 줄이 아니라 정렬이다:
                          메타 줄이 없는 카드는 이름·분류가 중앙에, 있는 카드는 세 줄이 중앙에 서고 높이는 같다.
                          썸네일은 같은 축에 두되 <b>self-center가 아니라 self-start + mt-2</b>다((80 − 64) / 2 = 8px) — 제안을 펼쳐 카드가 길어질 때
                          가운데 정렬이면 사진이 따라 내려가 어색했다. 오른쪽 열(배지·버튼)도 같은 이유로 sm:h-20에 고정한다.
                        */}
                        <div>
                        {(() => {
                          const swapped = isSwapped(slot.day, slot.order, slot.place.id)
                          const evidence =
                            swapped && slot.quietness === null ? recallSwapEvidence(slot.place.id) : null
                          if (evidence?.kind === 'nearby') {
                            return (
                              <p className="bg-fill text-muted rounded-chip m-0 mt-1.5 w-fit px-2.5 py-1 text-[12px] leading-snug">
                                가까운 곳에서 고른 장소 · 예측 대상이 아니에요
                              </p>
                            )
                          }
                          return slot.gapMessage ? (
                            <p className="bg-fill text-muted rounded-chip m-0 mt-1.5 w-fit px-2.5 py-1 text-[12px] leading-snug">
                              {slot.gapMessage}
                            </p>
                          ) : null
                        })()}

                        {/*
                          ■ 메타 줄 — 제안 신호 (2026-09-17 정리)

                          <b>읽는 순서는 배지 → 성수기 → 제안</b>이다. 성수기는 이 장소의 성질이라 이름 옆 느낌표(HintDot)로 올라갔고,
                          여기 남는 것은 행동 제안 하나다. 배지보다 한 단계 옅은 hint 톤.

                          <p>제안 신호에 <b>개수</b>를 적는다 — 옮기기·맞바꾸기 중 서버가 보낸 것의 수. 펼치기 전에 누를지 정할 수 있다.

                          <p>펼친 안쪽은 두 안을 <b>같은 구조</b>로 세운다: 왼쪽에 무엇을·얼마나, 오른쪽에 버튼.
                          설명을 먼저 읽고 누르게 한다. 버튼 이름은 동사 하나 — 날짜와 상대 이름은 이미 왼쪽에 있다.
                          숫자 중 <b>개선폭만 brand-deep</b>(틸 글자는 brand-deep이 규칙이다 — 밝은 brand는 글자로 2.2:1),
                          나머지 숫자는 기본 글자색. 맞바꾸기의 상대 변화는 오르든 내리든 기본색으로 <b>그대로 적는다</b> —
                          상대가 손해 보는 것을 숨기면 합만 좋아 보인다. 숫자는 전부 서버 응답의 값이고 화면은 받은 두 한적도의 차이를 적을 뿐이다.

                          <p>"여행 기간은 그대로"는 기능 설명이라 펼친 안쪽에만 둔다. key를 장소 id로 둔다 — 옮기거나 맞바꾸면 같은 자리에
                          다른 장소가 오는데 펼친 상태가 남으면 다음 제안이 저절로 열린 채 보인다.

                        */}
                        {(() => {
                          const s = slot.quietness === null ? undefined : suggestionOf(slot.day, slot.order)
                          const count = s ? Number(s.move !== null) + Number(s.swap !== null) : 0
                          /* 날짜 재배치로 옮긴 칸. 제안이 서던 바로 그 자리(분류·상세보기 아래)에 선다. 되돌리기는 원안의 그 날 끝에 도로 붙인다 — 자리까지는 못 돌린다 */
                          const from = baselineDayOf(slot.place.id)
                          const movedFrom = from !== null && from !== slot.day ? from : null
                          if (movedFrom === null && count === 0) {
                            return null
                          }
                          const key = cardKeyOf(slot.day, slot.order, slot.place.id)
                          const open = openTickets.has(key)
                          return (
                            <div className="flex flex-wrap items-center gap-x-3">
                              {movedFrom !== null && (
                                <p className="text-brand-deep m-0 flex items-center gap-1.5 py-1.5 text-[12px] leading-none font-medium">
                                  {movedFrom}일차에서 옮김
                                  <button
                                    type="button"
                                    className="press text-brand-deep cursor-pointer rounded-full bg-transparent p-0 text-[12px] font-semibold underline underline-offset-2"
                                    onClick={() => leaveThen([key], () => moveToDay(slot.day, slot.order - 1, movedFrom))}
                                  >
                                    되돌리기
                                  </button>
                                </p>
                              )}
                              {count > 0 && (
                                <button
                                  type="button"
                                  aria-expanded={open}
                                  aria-controls={`ticket-${key}`}
                                  onClick={() => toggleTicket(key)}
                                  className="text-hint hover:text-muted flex w-fit cursor-pointer items-center gap-1 bg-transparent p-0 py-1.5 text-[12px] leading-none font-medium whitespace-nowrap"
                                >
                                  더 여유로운 일정
                                  <ChevronDown
                                    size={14}
                                    className={`transition-transform motion-reduce:transition-none ${open ? 'rotate-180' : ''}`}
                                  />
                                </button>
                              )}
                            </div>
                          )
                        })()}
                        </div>

                      </div>

                      {/*
                        ■ 제안 티켓 (2026-09-17, 사용자 시안)

                        펼치면 카드 한 줄 아래에 <b>카드 전체 폭</b>으로 선다(넓은 화면 order-4 · basis-full, 카드가 flex-wrap).
                        좁은 화면에서는 DOM 순서 그대로 이름 열과 "새로운 곳 발견하기" 사이에 선다.

                        <p>한 장 = 한 안(옮기기 / 교체). 서버가 둘 다 보내면 <b>두 장이 세로로 쌓인다</b> — 그래서 한 장을 낮게 잡는다(위아래 12px).
                        왼쪽은 이름표(TIME OFF) · 제목(무엇을) · 장소별 변화(얼마나), 절취선 오른쪽 꼬리표는 합계와 버튼.
                        좁은 화면은 꼬리표를 둘 폭이 없어 절취선을 가로로 긋고 꼬리표를 아래 줄로 내린다.

                        <p>절취선 양 끝의 홈은 카드 바탕색(surface) 원을 선 위에 반쯤 걸친 것이다 — 티켓을 오려낸 것처럼 보인다.
                        넓은 화면은 선의 위·아래 끝, 좁은 화면은 왼·오른 끝.

                        <p>숫자: 개선폭(옮기기 합계 · 원래 장소 변화 · 교체 합계)만 brand-deep, 교체 상대의 변화는 오르든 내리든 기본색으로 <b>그대로 적는다</b> —
                        상대가 손해 보는 것을 숨기면 합만 좋아 보인다. 전부 서버 응답의 값이고 화면은 받은 두 한적도의 차이를 적을 뿐이다.
                      */}
                      {(() => {
                        const key = cardKeyOf(slot.day, slot.order, slot.place.id)
                        const s = slot.quietness === null ? undefined : suggestionOf(slot.day, slot.order)
                        if (!s || !openTickets.has(key) || slot.quietness === null) {
                          return null
                        }
                        const now = slot.quietness
                        /* 음수는 하이픈이 아니라 마이너스 기호 — 서버 문장과 같은 모양 */
                        const change = (value: number) => (value > 0 ? `+${value}` : value < 0 ? `\u2212${-value}` : '0')
                        const Ticket = ({
                          title,
                          columns,
                          totalLabel,
                          total,
                          action,
                          ariaLabel,
                          onApply,
                        }: {
                          title: string
                          columns: Array<{ label: string; value: string; strong: boolean }>
                          totalLabel: string
                          total: number
                          action: string
                          ariaLabel: string
                          onApply: () => void
                        }) => (
                          <div className="bg-brand-tint rounded-ui flex flex-col sm:flex-row">
                            <div className="flex min-w-0 flex-1 flex-col gap-1 px-4 py-3">
                              <span className="text-brand-deep text-[11px] leading-none font-semibold tracking-[0.08em]">TIME OFF</span>
                              <p className="text-fg m-0 text-[14px] leading-snug font-bold break-keep">{title}</p>
                              <div className={`mt-0.5 grid gap-x-4 gap-y-1 ${columns.length > 1 ? 'grid-cols-2' : 'grid-cols-1'}`}>
                                {columns.map((column) => (
                                  <div key={column.label} className="min-w-0">
                                    <p className="text-muted m-0 truncate text-[11.5px] leading-snug" title={column.label}>
                                      {column.label}
                                    </p>
                                    <p
                                      className={`m-0 text-[13px] leading-snug font-semibold tabular-nums ${
                                        column.strong ? 'text-brand-deep' : 'text-fg'
                                      }`}
                                    >
                                      {column.value}
                                    </p>
                                  </div>
                                ))}
                              </div>
                            </div>
                            <div className="border-brand-soft relative flex items-center justify-between gap-3 border-t border-dashed px-4 py-2 sm:w-28 sm:flex-none sm:flex-col sm:items-stretch sm:justify-between sm:gap-1 sm:border-t-0 sm:border-l sm:px-3 sm:py-3">
                              <span className="bg-surface absolute top-0 left-0 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full" aria-hidden="true" />
                              <span className="bg-surface absolute top-0 right-0 h-3 w-3 translate-x-1/2 -translate-y-1/2 rounded-full sm:top-auto sm:right-auto sm:bottom-0 sm:left-0 sm:-translate-x-1/2 sm:translate-y-1/2" aria-hidden="true" />
                              {/*
                                꼬리표는 왼쪽 내용보다 높아지지 않게 작게 둔다 — 티켓 높이는 왼쪽(이름표~장소별 변화)이 정하고,
                                꼬리표는 위아래로 벌려(justify-between) 이름표는 TIME OFF 줄에, 버튼 아랫변은 변화 줄 아랫변에 맞춘다.
                              */}
                              <div className="flex items-baseline gap-2 sm:flex-col sm:items-center sm:gap-1">
                                <span className="text-muted text-[11px] leading-none">{totalLabel}</span>
                                <span className="text-brand-deep text-[20px] leading-none font-bold tabular-nums">{change(total)}</span>
                              </div>
                              <button
                                type="button"
                                onClick={onApply}
                                aria-label={ariaLabel}
                                className="press bg-brand-deep hover:bg-fg h-8 flex-none cursor-pointer rounded-[9px] px-4 text-[12.5px] font-semibold whitespace-nowrap text-white sm:w-full sm:px-0"
                              >
                                {action}
                              </button>
                            </div>
                          </div>
                        )
                        return (
                          <div id={`ticket-${key}`} className="flex flex-col gap-2 px-4 pt-2 sm:order-4 sm:basis-full sm:px-0 sm:pt-0">
                            {s.move && (
                              <Ticket
                                title={`${s.move.toDay}일차 · ${formatKoreanDate(s.move.toDate)}로 옮기기`}
                                columns={[{ label: slot.place.name, value: `한적도 ${now} → ${s.move.quietness}`, strong: false }]}
                                totalLabel="개선"
                                total={s.move.gain}
                                action="옮기기"
                                ariaLabel={`${slot.place.name} ${s.move.toDay}일차로 옮기기`}
                                onApply={() => {
                                  leaveThen([key], () => moveToDay(slot.day, slot.order - 1, s.move!.toDay))
                                  reportReschedule(slot.place.id, 'MOVE')
                                }}
                              />
                            )}
                            {s.swap && (
                              <Ticket
                                title={`${s.swap.toDay}일차 ${withJosa(s.swap.withPlaceName, '과/와')} 교체하기`}
                                columns={[
                                  { label: slot.place.name, value: change(s.swap.originAfter - now), strong: true },
                                  {
                                    label: s.swap.withPlaceName,
                                    value: change(s.swap.partnerAfter - s.swap.partnerBefore),
                                    strong: false,
                                  },
                                ]}
                                totalLabel="합계"
                                total={s.swap.netGain}
                                action="교체하기"
                                ariaLabel={`${slot.place.name}을(를) ${s.swap.toDay}일차 ${s.swap.withPlaceName}과(와) 교체하기`}
                                onApply={() => {
                                  leaveThen(
                                    [key, cardKeyOf(s.swap!.toDay, s.swap!.withOrder, s.swap!.withPlaceId)],
                                    () => swapSlots(slot.day, slot.order - 1, s.swap!.toDay, s.swap!.withOrder - 1),
                                  )
                                  reportReschedule(slot.place.id, 'SWAP')
                                }}
                              />
                            )}
                          </div>
                        )
                      })()}

                      {/*
                        행동 자리. 좁은 화면에서는 카드 아래를 가로지르는 버튼이고,
                        넓은 화면에서는 오른쪽 끝의 작은 버튼이다.

                        ■ 폭은 <b>가장 긴 버튼 글자가 정한다</b> (w-28 → w-38, 2026-08-30)

                        여기 서는 버튼은 셋 중 하나다 — "새로운 곳 발견하기" · "가까운 곳" ·
                        "되돌리기". 셋 다 {@code whitespace-nowrap}이라 <b>줄바꿈으로 도망가지
                        않는다.</b> 좁으면 접히는 대신 글자가 버튼 밖으로 삐져나온다.

                        가장 긴 "새로운 곳 발견하기"는 13px에서 한글 여덟 자 + 공백 둘이라
                        <b>110px쯤</b> 되는데, 예전 폭 w-28(112px)에서 좌우 여백(px-3, 24px)을
                        빼면 글자가 쓸 수 있는 자리가 88px뿐이었다. 20px 넘게 넘쳤다.

                        w-38(152px)이면 글자 자리가 128px이라 17px이 남는다. 여유를 둔 이유는
                        <b>Pretendard가 못 뜨는 환경</b> 때문이다 — 대체 글꼴(Apple SD Gothic
                        Neo·system-ui)은 자폭이 조금씩 넓어 딱 맞춰 두면 그런 기기에서만 다시 넘친다.

                        ⚠️ 2026-09-17에 "새로운 곳"으로 줄이며 w-28로 좁혔다가 글자와 함께 되돌렸다.

                        ⚠️ <b>폭을 고정하는 것 자체는 유지한다.</b> 버튼마다 글자 길이가 달라
                        auto로 두면 카드마다 버튼 시작점이 어긋나, 목록을 훑을 때 눈이 매번
                        다른 자리를 찾는다. 고치는 것은 "고정이냐"가 아니라 "얼마로 고정하냐"다.

                        ⚠️ 버튼 글자를 늘릴 일이 생기면 <b>이 폭을 함께 본다.</b>
                      */}
                      {/* 넓은 화면의 배지와 버튼은 붙여서(gap-1.5) 80px 열 가운데에 모은다 — 위아래 끝으로 벌리면 배지가 버튼과 떨어져 짝으로 안 읽혔다 (2026-09-17) */}
                      <div className="px-4 pt-2.5 pb-2.5 sm:order-3 sm:flex sm:h-20 sm:w-38 sm:flex-none sm:flex-col sm:items-end sm:justify-center sm:gap-1.5 sm:self-start sm:p-0">
                        {/*
                          넓은 화면에서는 배지가 사진에서 내려와 버튼 위에 선다.
                          폭을 고정(w-32)하는 이유는 배지 글자 길이가 등급마다 달라서다 —
                          그대로 두면 카드마다 버튼 시작점이 달라져, 목록을 훑을 때
                          눈이 매번 다른 자리를 찾아야 한다.

                          좁은 화면의 배지와 마크업이 겹치지만 사진과 달리 <b>받아올 것이 없어</b>
                          비용이 없다. 사진은 하나로 두고 order로 옮긴 것과 판단이 다른 이유다.
                        */}
                        {slot.level !== null && slot.levelLabel !== null && (
                          <span className="hidden sm:block">
                            <CongestionBadge
                              level={slot.level}
                              label={slot.levelLabel}
                              quietness={slot.quietness ?? undefined}
                              size="sm"
                            />
                          </span>
                        )}

                        {isSwapped(slot.day, slot.order, slot.place.id) ? (
                          /*
                            바꾼 자리는 점수가 있든 없든 <b>되돌리기</b>가 먼저다 (2026-09-15).
                            예전에는 점수 없는 칸을 먼저 가려 "가까운 곳"이 섰다 — 발견 카드나 근처
                            목록으로 바꾼 자리는 되돌릴 버튼이 없었다. 되돌린 뒤 다시 고르면 된다.

                            되돌리기는 날짜 목록의 원안 줄과 <b>같은 모양</b>이다 —
                            테두리만 있는 조용한 버튼. 이 화면에서 "원래대로"는 늘 이렇게 생겼다.
                          */
                          <button
                            type="button"
                            className="press rounded-ui border-line bg-surface text-fg hover:bg-bg h-11 w-full cursor-pointer border text-sm font-semibold whitespace-nowrap sm:h-9 sm:w-full sm:px-3 sm:text-[13px]"
                            onClick={() => handleRevert(slot.day, slot.order)}
                            aria-label={`${slot.place.name} 되돌리기`}
                          >
                            되돌리기
                          </button>
                        ) : quietness === null || level === null ? (
                          /*
                            진단되지 않은 자리에도 <b>장소를 바꿀 길은 연다.</b>

                            예전에는 여기를 비워 뒀다. 점수를 못 매기니 추천도 못 한다는
                            이유였는데, 그 바람에 밥집 셋으로 코스를 짠 사용자는
                            <b>바꿀 방법 자체가 없었다.</b> 우리가 점수를 못 매기는 것이지
                            사용자가 다른 밥집을 고르고 싶지 않은 것이 아니다.

                            문구가 "새로운 곳 발견하기"가 아니라 "가까운 곳"인 이유: 열리는 것이
                            추천 목록이 아니다. 같은 분류에서 가까운 순으로 늘어놓을 뿐이고,
                            어디가 더 나은지는 말하지 않는다. 버튼 이름이 그 차이를 미리 알린다.

                            사유는 이 자리가 아니라 <b>이름 아래</b>에 적는다. 여기는 폭이 좁아
                            (sm:w-38) 문장이 서너 줄로 접힌다.
                          */
                          <button
                            type="button"
                            /*
                              ⚠️ hover에서 <b>틸이 되지 않는다.</b> 옆의 "새로운 곳 발견하기"가
                              브랜드 테두리로 서 있어서, 이쪽이 hover에서 틸이 되면
                              <b>손을 올린 순간 그 버튼의 평상시 모습</b>이 되어 둘이 섞인다.
                              조용한 버튼의 hover는 색이 아니라 <b>바탕</b>이 맡는다 —
                              같은 카드의 "되돌리기"와 SECONDARY_BUTTON이 쓰는 방식 그대로다.
                            */
                            className="press rounded-ui border-line bg-surface text-muted hover:bg-bg hover:text-fg h-11 w-full cursor-pointer border text-sm font-semibold whitespace-nowrap sm:h-9 sm:w-full sm:px-3 sm:text-[13px]"
                            onClick={() =>
                              setSheet({
                                day: slot.day,
                                index: slot.order - 1,
                                placeId: slot.place.id,
                                placeName: slot.place.name,
                                visitDate: slot.visitDate,
                                quietness: null,
                                level: null,
                              })
                            }
                            aria-label={`${slot.place.name} 근처의 같은 분류 장소 보기`}
                          >
                            가까운 곳
                          </button>
                        ) : (
                          /*
                            <b>상태는 붉게, 행동은 틸로.</b> 이 버튼은 브랜드색이다.

                            <p>이 버튼이 하는 일은 경고가 아니라 <b>다음 걸음의 안내</b>다.
                            "붐빈다"는 사실은 바로 위 배지와 순서 번호 원이 이미 붉게 말하고
                            있어서, 버튼까지 붉으면 같은 말을 세 번 하게 된다 —
                            {@code levelStyles}가 카드 왼쪽 색 띠를 걷어낼 때 센 그 세 번이다.
                            띠를 그 이유로 없앴으면서 버튼은 남겨 두고 있었다.

                            <p>⚠️ 채운 빨강 → 붉은 테두리 → <b>틸 테두리</b>로 두 번 옮겼다.
                            채운 경고색은 <b>사용자가 직접 짠 코스</b>에 대고 "잘못됐으니 무르라"고
                            재촉하는 것으로 읽혔다. 빨간 버튼은 "고쳐라"이고 틸 버튼은 "가보자"다.

                            <p>⚠️ brand가 아니라 <b>brand-deep</b>이다. 밝은 틸(--c-brand)은
                            흰 카드 위에서 2.17:1이라 테두리로 서지 못한다 — brand는 배경 전용이고
                            글자·테두리·초점링은 brand-deep이라고 팔레트가 이미 정해 두었다.

                            <p>⚠️ <b>채우지 않는다.</b> 이 화면에는 채운 브랜드 버튼이 이미 하나
                            있다(sticky의 "최종 코스 확인하기"). 카드마다 채우면 화면에 하나뿐이어야
                            할 주요 행동과 경쟁한다.
                          */
                          <button
                            type="button"
                            className={`press rounded-ui h-11 w-full cursor-pointer text-sm font-semibold whitespace-nowrap sm:h-9 sm:w-full sm:px-3 sm:text-[13px] ${
                              slot.level === 'CROWDED'
                                ? 'border-brand-deep bg-surface text-brand-deep hover:bg-brand-tint border'
                                : 'border-line bg-surface text-muted hover:bg-bg hover:text-fg border'
                            }`}
                            onClick={() =>
                              setSheet({
                                day: slot.day,
                                index: slot.order - 1,
                                placeId: slot.place.id,
                                placeName: slot.place.name,
                                visitDate: slot.visitDate,
                                quietness,
                                level,
                              })
                            }
                            /*
                              ■ "장소 바꾸기" → "다른 곳 둘러보기" → <b>"새로운 곳 발견하기"</b>

                              "바꾸기"를 뺀 이유: 바꾸라는 말은 지금 고른 곳이 틀렸다는
                              지적으로 읽힌다 — 사용자가 직접 짠 코스에 대고 시스템이
                              무르라고 하는 셈이다.

                              <p>"둘러보기"로 한 번 내렸다가 <b>"발견하기"로 되돌렸다</b>
                              (2026-08-30). 내렸던 근거는 "눌러도 발견되지 않는다 — 후보 셋이
                              뜰 뿐"이었는데, 그 셋은 <b>매번 다른 셋</b>이다(가중 무작위).
                              시트 안에서도 "오늘 발견할 수 있는 장소는 달라질 수 있어요"라고
                              말하고, 결과 화면은 "다른 곳 N곳 발견"으로 받는다 —
                              들어가는 문·안에서 하는 말·나오는 문이 <b>한 낱말로 이어진다.</b>

                              <p>"다른"이 아니라 <b>"새로운"</b>인 이유: 짝인 날짜 쪽이
                              "더 여유로운 날"이라 여기도 꾸밈말이 필요한데, 장소에는
                              한적해진다는 약속을 걸 수 없다(위 회피 경로 주석 참고).
                              "새로운"은 <b>약속하지 않으면서 짝의 모양을 맞춘다.</b>

                            */
                            aria-label={`${slot.place.name} 대신 갈 만한 새로운 곳 발견하기`}
                          >
                            새로운 곳 발견하기
                          </button>
                        )}
                        </div>
                      </div>
                    </li>
                    )
                  })}
                </ol>
              </section>
            )
          })}

          <div className="flex justify-end px-0.5">
            <ListEdgeJump targetId="course-top" direction="up" label="코스" />
          </div>
          <div id="course-bottom" className="scroll-mt-20" />
          </div>

          {/*
            좁은 화면의 다음 단계 버튼. 아래에 붙어 따라온다.
            아래 고정 막대를 걷어내서 이제 어느 폭에서나 바닥에 붙는다.

            <b>lg에서는 감춘다.</b> 넓은 화면에서는 이 막대가 화면 아래를 가로질러
            왼쪽 패널의 날짜 목록 끝을 덮었다. 거기서는 같은 버튼이 종합 지수 아래에
            이미 서 있으므로 이 막대는 가리기만 한다.
          */}
          {/*
            z-30 — 이 막대는 본문 위에 떠 있어야 한다. 값을 주지 않으면 뒤에 오는
            형제(특히 지도)에 덮인다. 시트(z-50)보다는 아래다.
          */}
          <div className="from-bg/0 to-bg sticky bottom-0 z-30 mt-1 bg-gradient-to-b to-[30%] pt-3.5 pb-5 lg:hidden">
            {stepActions}
          </div>
        </div>
      )}

      {!diagnosis && current.phase === 'loading' && <p className="text-[13px]">진단하는 중…</p>}

      {/* 장소 상세 창. 대안 시트와 같은 층(z-50)이라 둘이 동시에 뜨지 않게 각자 열고 닫는다 */}
      {detail && (
        <PlaceDetailSheet
          placeId={detail.place.id}
          placeName={detail.place.name}
          categoryName={detail.place.categoryName}
          imageUrl={detail.place.imageUrl}
          quietness={detail.quietness}
          level={detail.level}
          levelLabel={detail.levelLabel}
          onClose={() => setDetail(null)}
        />
      )}

      {sheet && (
        <AlternativeSheet
          originName={sheet.placeName}
          originPlaceId={sheet.placeId}
          originQuietness={sheet.quietness}
          originLevel={sheet.level}
          visitDate={sheet.visitDate}
          /* 제목이 "다른 경주를 둘러볼까요?"로 범위를 밝힌다. 슬러그가 아니라 이름을 넘긴다 */
          regionName={regionNameOf(plan.region)}
          /*
            ■ 여행 <b>전체</b>에 담긴 곳을 뺀다 — 그 날치가 아니다 (2026-08-30 고침)

            {@code state.days[sheet.day - 1]}이었다. 그래서 <b>Day 1에 담은 곳이
            Day 2 추천에 떴고</b>, 고르면 같은 장소가 한 여행에 두 번 들어갔다.

            <p>편집 화면은 같은 곳을 여러 번 담는 것을 <b>막지 않는다</b>(CoursePage의
            {@code chosenCounts} — 세어서 알려줄 뿐이다). 사용자가 직접 짠 코스를
            시스템이 무르지 않는다는 원칙이다. <b>그러나 추천은 다르다.</b>
            사용자가 알고 두 번 담는 것과, 시스템이 이미 담긴 곳을 "다른 곳"이라며
            내미는 것은 같은 일이 아니다.

            <p>{@code flat()}이 원래 자리도 함께 뺀다 — 교체하려는 그 장소가
            대안 목록에 다시 오르지 않아야 하므로 그편이 맞다.
          */
          excludePlaceIds={state.days.flat()}
          planKey={planKeyOf(plan.region, plan.startDate, plan.nights)}
          onClose={() => setSheet(null)}
          onSelect={handleSelectAlternative}
        />
      )}
    </div>
  )
}
