import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'
import { CourseMap } from '../components/CourseMap'
import { PlaceDetailSheet } from '../components/PlaceDetailSheet'
import { useDragSort } from '../hooks/useDragSort'
import { CARD, CHIP_BUTTON, NOTICE, PRIMARY_BUTTON, TEXT_INPUT } from '../components/styles'
import { ApiRequestError, fetchPlaces } from '../services/api'
import { recallPlaces } from '../services/placeCache'
import { useFavorites } from '../state/favoriteContext'
import { useTrip } from '../state/tripContext'
import type { Place } from '../types/api'
import { formatDuration, formatKoreanDate } from '../utils/date'

type LoadState =
  | { phase: 'loading' }
  | { phase: 'loaded' }
  | { phase: 'error'; message: string }

/**
 * 모바일에서 손가락으로 누를 수 있는 최소 크기(36px)를 지킨다.
 *
 * 권고치(44px)보다는 작다. 세 버튼이 서로 붙어 있어서 닿는 자리를 44px로 넓히면
 * 서로 겹치고, 위로 옮기려다 <b>빼기</b>가 눌리는 사고가 난다 — 되돌릴 수 없는 쪽이 이겨서는 안 된다.
 * 넓히려면 버튼 사이를 벌리는 것이 먼저다. (index.css의 .touch-hitbox 주석 참고)
 *
 * press는 눌림 반응이다. 순서를 바꾸는 버튼은 화면이 즉시 변하지 않는 경우가 있어
 * (맨 위 항목의 '위로'는 잠겨 있다) 손끝 반응이 특히 필요하다.
 */
/**
 * 검색어를 친 뒤 실제로 부르기까지 기다리는 시간.
 *
 * 글자마다 부르면 "불" "불국" "불국사"로 세 번 나가고, 앞의 둘은 버려진다.
 * 너무 길면 다 치고 나서 멈칫하는 느낌이 든다.
 */
const DEBOUNCE_MS = 250

/** 검색 전에 보여줄 추천 장소 수 */
const PICK_COUNT = 6

/** 그중 펼치지 않아도 보이는 수. 390px에서 칩 두 줄 안쪽이다 */
const PICK_PREVIEW_COUNT = 3

/** 추천 장소를 섞어 뽑을 대표 관광지 수. 서버 검색 limit 상한(100)과 같다 */
const REPRESENTATIVE_POOL = 100

/**
 * 음식점(FD)·숙박(AC)·축제(EV)와 리조트·콘도는 코스 칩으로 권하지 않는다.
 *
 * <p>서버 {@code PlaceCategories.isCourseCandidate}를 따라 한다. 다만 응답의 categoryCode는
 * <b>대분류뿐</b>이라 VE05(리조트)를 코드로 못 가른다 — 경주 대표 관광지에 리조트·콘도가 5곳
 * 섞여 있어(2026-09-15 실측) 이름으로 거른다.
 */
function isCourseCandidate(place: Place): boolean {
  return !['FD', 'AC', 'EV'].includes(place.categoryCode) && !/리조트|콘도/.test(place.name)
}

/** Fisher–Yates. 원본을 건드리지 않는다 */
function shuffle<T>(items: T[]): T[] {
  const result = [...items]
  for (let i = result.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[result[i], result[j]] = [result[j], result[i]]
  }
  return result
}

const ICON_BUTTON =
  'press grid h-9 w-9 place-items-center cursor-pointer rounded-chip bg-transparent text-[15px] text-muted hover:bg-bg hover:text-fg disabled:cursor-not-allowed disabled:text-line disabled:hover:bg-transparent'

/**
 * 검색 전 장소 칩 한 무리. 누르면 지금 일차에 담고, 체크된 칩을 다시 누르면 그날에서 뺀다.
 *
 * <p><b>previewCount</b>만큼만 먼저 보이고 나머지는 펼쳐야 보인다. 0이면 제목만 선 채 접혀 있다 —
 * 칩이 길게 늘어서면 아래의 코스 목록이 첫 화면 밖으로 밀려난다.
 */
function PlaceChips({
  title,
  places,
  addedIds,
  onToggle,
  previewCount,
}: {
  title: string
  places: Place[]
  /** 지금 일차에 담긴 장소 id. 체크 표시는 여행 전체가 아니라 이 날 기준이다 — 누르면 이 날에서 빠지므로 */
  addedIds: readonly string[]
  onToggle: (placeId: string) => void
  previewCount: number
}) {
  const [open, setOpen] = useState(false)
  const hiddenCount = places.length - previewCount
  const shown = open ? places : places.slice(0, previewCount)
  return (
    <div className="mb-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <p className="text-hint m-0 text-[12.5px]">
          {title}
          {previewCount === 0 && ` ${places.length}곳`}
        </p>
        {hiddenCount > 0 && (
          <button
            type="button"
            aria-expanded={open}
            onClick={() => setOpen((value) => !value)}
            className="touch-hitbox text-brand-deep inline-flex cursor-pointer items-center gap-1 border-0 bg-transparent p-0 text-[12.5px] font-semibold"
          >
            {open ? '접기' : previewCount === 0 ? '펼치기' : `${hiddenCount}곳 더 보기`}
            <svg
              width="10"
              height="10"
              viewBox="0 0 10 10"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
              strokeLinejoin="round"
              className={`transition-transform ${open ? 'rotate-180' : ''}`}
              aria-hidden="true"
            >
              <path d="M2 3.5 5 6.5l3-3" />
            </svg>
          </button>
        )}
      </div>
      {shown.length > 0 && (
      <ul className="flex flex-wrap gap-2">
        {shown.map((place) => {
          const added = addedIds.includes(place.id)
          return (
            <li key={place.id} className="max-w-full">
              <button
                type="button"
                className={`press rounded-chip inline-flex min-h-9 max-w-full cursor-pointer items-center gap-1.5 border px-3 text-[13px] font-semibold ${
                  added
                    ? 'border-brand-soft bg-brand-tint text-brand-deep'
                    : 'border-line bg-surface text-fg hover:border-brand-soft'
                }`}
                onClick={() => onToggle(place.id)}
                aria-pressed={added}
                aria-label={added ? `${place.name} 빼기` : `${place.name} 담기`}
              >
                <svg
                  width="12"
                  height="12"
                  viewBox="0 0 12 12"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className={`flex-none ${added ? '' : 'text-hint'}`}
                  aria-hidden="true"
                >
                  {added ? <path d="M2.5 6.2 5 8.6l4.5-5" /> : <path d="M6 2.5v7M2.5 6h7" />}
                </svg>
                <span className="truncate">{place.name}</span>
              </button>
            </li>
          )
        })}
      </ul>
      )}
    </div>
  )
}

export function CoursePage() {
  const navigate = useNavigate()
  const location = useLocation()
  const { state, addPlace, removePlace, reorderPlace, markBaseline } = useTrip()
  const plan = state.plan

  /**
   * 홈의 "이 장소로 여행가기"가 실어 보낸 장소. <b>1일차에 담긴 채로 시작한다.</b>
   *
   * <p>버튼이 "이 장소로"라고 말했으므로 그 장소가 코스에 있어야 말이 지켜진다.
   * 조건 화면까지만 채우고 빈 코스를 내밀면, 사용자는 방금 읽은 그 곳을
   * <b>검색창에 다시 쳐서</b> 찾아야 한다.
   *
   * <p>이름은 이미 손에 있다 — 홈이 목록을 받을 때 장소를 기억해 두었으므로
   * ({@code placeCache}) 검색 결과를 기다리지 않고 그려진다.
   *
   * <h3>⚠️ 한 번만 담는다</h3>
   * 라우터 state는 <b>화면이 다시 그려져도 그대로 있다.</b> 그냥 두면 장소를 지운 순간
   * 다시 담기고, 지울 수 없는 칸이 된다. 담았다는 사실을 ref로 기억해 두는 이유다
   * (상태로 두면 그 값을 바꾸느라 한 번 더 그려진다).
   *
   * <p>담기 전에 <b>1일차가 비어 있는지</b> 본다. 뒤로 갔다 돌아온 경우처럼
   * 이미 짜 놓은 코스가 있으면 남의 자리를 밀고 들어가지 않는다.
   */
  const seeded = useRef(false)
  const seedPlaceId = (location.state as { seedPlaceId?: string } | null)?.seedPlaceId

  useEffect(() => {
    if (seeded.current || !seedPlaceId || !plan) {
      return
    }
    seeded.current = true
    if (state.days[0]?.length === 0) {
      addPlace(1, seedPlaceId)
    }
    // plan·days는 담을지 <b>정하는 순간</b>의 값만 보면 된다. 의존성에 넣으면
    // 장소를 담아 days가 바뀌는 순간 이 effect가 다시 돌아 자기 자신을 쫓는다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seedPlaceId])

  const [places, setPlaces] = useState<Place[]>([])
  const [load, setLoad] = useState<LoadState>({ phase: 'loading' })
  const [currentDay, setCurrentDay] = useState(1)
  /* 이름을 눌러 연 장소 상세. 진단 전이라 한적도는 넘기지 않는다(편집 화면에 점수를 보이지 않는 규칙) */
  const [detail, setDetail] = useState<Place | null>(null)

  /**
   * 검색창에 친 글자. <b>비어 있으면 검색 목록을 부르지 않는다</b> —
   * 그 자리에는 찜한 장소·추천 장소 칩이 선다(아래 picks).
   */
  const [keyword, setKeyword] = useState('')

  const region = plan?.region

  /**
   * 검색 전 추천 장소 (2026-09-15).
   *
   * <p>그 지역 <b>대표 관광지</b>(중심 관광지 최대 100곳)를 받아 화면에서 섞어 몇 곳만 세운다.
   * 한적 예측 상위에서 뽑던 것(2026-09-14)을 걷었다 — 한적한 곳만 떠서 처음 담아 보는
   * 사람이 아는 이름을 못 만났고, 진단해 볼 거리가 없는 코스가 됐다.
   *
   * <p>⚠️ <b>앞에서 자르지 않고 섞는다.</b> 서버 순서는 인기순이라 앞 6곳을 그대로 쓰면
   * 모두에게 같은 최상위 명소를 내민다. 섞으면 100곳 안에서 고르게 돈다.
   *
   * <p>화면에는 이름만 선다. 점수·배지를 붙이지 않는다 — 코스 편집 화면에 한적도를
   * 드러내지 않는다는 규칙(CLAUDE.md 3.1)은 그대로다.
   *
   * <p>같은 지역은 한 번 뽑은 목록을 기억한다. 검색했다 비울 때마다 칩이 바뀌면
   * 방금 본 곳을 잃는다. 곁들이는 정보라 실패해도 조용히 비워 둔다.
   */
  const [picks, setPicks] = useState<Place[]>([])
  const picksCache = useRef(new Map<string, Place[]>())

  const { favorites } = useFavorites()
  /* place가 null인 찜(낙관적으로 막 넣은 것·지역 모르는 옛 찜)은 좌표가 없어 지도에 못 올리므로 뺀다 */
  const favoritePlaces = useMemo(
    () =>
      favorites
        .filter((favorite) => favorite.region === region)
        .map((favorite) => favorite.place)
        .filter((place): place is Place => place !== null),
    [favorites, region],
  )

  useEffect(() => {
    if (!region) {
      return
    }
    const cached = picksCache.current.get(region)
    if (cached) {
      setPicks(cached)
      return
    }
    setPicks([])
    const controller = new AbortController()
    fetchPlaces(region, { limit: REPRESENTATIVE_POOL, signal: controller.signal })
      .then((representatives) => {
        const list = shuffle(representatives.filter(isCourseCandidate)).slice(0, PICK_COUNT)
        picksCache.current.set(region, list)
        setPicks(list)
      })
      .catch(() => {})
    return () => controller.abort()
  }, [region])

  useEffect(() => {
    if (!region) {
      return
    }
    if (!keyword.trim()) {
      setPlaces([])
      setLoad({ phase: 'loaded' })
      return
    }
    const controller = new AbortController()

    setLoad({ phase: 'loading' })
    /*
     * 글자마다 부르지 않는다. 타이핑 중에는 요청이 계속 갈아엎히면서 화면이 깜빡이고,
     * 서버는 버려질 결과를 계속 계산한다. 잠깐 멈췄을 때 한 번만 부른다.
     */
    const timer = setTimeout(() => {
    fetchPlaces(region, { keyword, signal: controller.signal })
      .then((result) => {
        setPlaces(result)
        setLoad({ phase: 'loaded' })
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === 'AbortError') {
          return
        }
        setLoad({
          phase: 'error',
          message:
            error instanceof ApiRequestError ? error.message : '장소를 불러오지 못했습니다.',
        })
      })
    }, DEBOUNCE_MS)

    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [region, keyword])

  /**
   * 지금 코스에 담겨 있는 장소들. <b>목록에 없어도 기억해 둔 것에서 찾아온다.</b>
   *
   * 예전에는 화면에 떠 있는 목록에서만 찾았다. 그래서 "피자옥"을 검색해 담고 검색창을
   * 비우면 목록이 대표 관광지로 바뀌면서 피자옥이 사라졌고, 이름 자리에 id(숫자)가 뜨고
   * 지도 마커도 없어졌다. 담긴 장소는 목록과 무관하게 알고 있어야 한다.
   */
  const chosenPlaces = useMemo(
    () => recallPlaces(state.days.flat()),
    [state.days],
  )

  // 장소 ID로 빠르게 찾기 위한 표. 담긴 장소를 먼저 깔고 목록을 덮어 최신 값이 이긴다.
  const placesById = useMemo(() => {
    return new Map([...chosenPlaces, ...places].map((place) => [place.id, place]))
  }, [chosenPlaces, places])

  /**
   * 지도에 올릴 장소. 검색 결과에 <b>담긴 장소를 더한다.</b>
   *
   * 지도는 경로(routes)로 받은 id를 이 목록에서 찾아 마커를 찍는다. 담긴 곳이 여기 없으면
   * 선은 그어지는데 마커만 빠져, 코스에 넣은 음식점이 지도에서 통째로 사라진다.
   */
  const mapPlaces = useMemo(() => {
    const listed = new Set(places.map((place) => place.id))
    return [...places, ...chosenPlaces.filter((place) => !listed.has(place.id))]
  }, [places, chosenPlaces])

  const currentDayPlaceIds = useMemo(
    () => state.days[currentDay - 1] ?? [],
    [state.days, currentDay],
  )

  /**
   * 칩 누르기 — 이 날에 없으면 담고, 있으면 뺀다.
   *
   * <p>같은 곳이 이 날 두 번 담겼으면 <b>마지막 것</b>만 뺀다. 칩은 방금 담은 것을 되돌리는 자리라
   * 먼저 짜 둔 앞쪽 칸을 건드리지 않는다. 검색 결과의 "추가" 버튼은 그대로 여러 번 담는다.
   */
  const togglePlace = useCallback(
    (placeId: string) => {
      const index = currentDayPlaceIds.lastIndexOf(placeId)
      if (index >= 0) {
        removePlace(currentDay, index)
      } else {
        addPlace(currentDay, placeId)
      }
    },
    [currentDayPlaceIds, currentDay, addPlace, removePlace],
  )

  /**
   * 줄마다의 React 키.
   *
   * <h3>왜 placeId를 그대로 쓸 수 없나</h3>
   * <b>같은 장소를 여러 번 담을 수 있다</b>(아침에 들렀다 저녁에 다시 오는 곳, 매일 돌아오는
   * 숙소). 그러면 {@code key={placeId}}가 겹치고, 키가 겹친 목록은 순서가 바뀔 때
   * React가 항목을 <b>복제하거나 잃는다.</b> 실제로 끌 때마다 장소가 늘어났다.
   *
   * <p>위/아래 버튼 시절에는 한 칸씩만 움직여 잘 드러나지 않았을 뿐, 원래 있던 결함이다.
   *
   * <h3>왜 index를 쓰지 않나</h3>
   * index를 키로 쓰면 순서가 바뀔 때 <b>DOM 노드가 자리에 남고 내용만 갈린다.</b>
   * 그러면 끌고 있던 손잡이가 다른 장소의 것이 되어 버려 포인터 붙듦(setPointerCapture)이
   * 엉뚱한 줄에 남는다. 키는 <b>장소를 따라다녀야</b> 한다.
   *
   * <p>그래서 "같은 장소의 몇 번째인가"를 붙인다. 중복이 없으면 언제나 {@code #0}이라
   * 사실상 placeId와 같고, 중복이 있을 때만 갈린다.
   *
   * <p>⚠️ 남는 자리 하나: <b>같은 장소를 같은 장소 너머로</b> 끌면 둘의 번호가 서로
   * 바뀐다. 복제는 나지 않지만 애니메이션이 어색할 수 있다. 슬롯마다 고유 id를 상태에
   * 두면 완전히 없어지는데, 그러면 저장·진단·복원이 함께 바뀌어야 해서 여기까지 했다.
   */
  const slotKeys = useMemo(() => {
    const seen = new Map<string, number>()
    return currentDayPlaceIds.map((placeId) => {
      const nth = seen.get(placeId) ?? 0
      seen.set(placeId, nth + 1)
      return `${placeId}#${nth}`
    })
  }, [currentDayPlaceIds])

  /*
    잡아 끌어 순서 바꾸기. 위/아래 버튼을 대신한다.

    한 칸 넘길 때마다 곧바로 reorderPlace를 부르므로, 손가락 아래에서 목록이 실제로
    움직인다 — 놓기 전에 결과를 확인할 수 있고, 미리보기 상태를 따로 들 필요도 없다.
  */
  const { draggingIndex: dragging, offsetY, handleProps } = useDragSort(
    currentDayPlaceIds.length,
    (from, to) => reorderPlace(currentDay, from, to),
  )

  const handleSelect = useCallback(
    (placeId: string) => addPlace(currentDay, placeId),
    [addPlace, currentDay],
  )

  // 지도는 경로 배열을 받는다. 편집 화면은 현재 일차 하나만 넘긴다.
  const currentDayRoute = useMemo(() => [currentDayPlaceIds], [currentDayPlaceIds])

  /* 조건 없이 들어온 경우. 편집할 기준이 없으므로 첫 화면으로 돌려보낸다. */
  if (!plan) {
    return <Navigate to="/plan" replace />
  }

  const totalDays = plan.nights + 1
  const allDaysFilled =
    state.days.length === totalDays && state.days.every((day) => day.length > 0)
  const emptyDays = state.days
    .map((day, index) => (day.length === 0 ? index + 1 : 0))
    .filter((day) => day > 0)
  const totalCount = state.days.flat().length
  /*
    장소별로 코스에 몇 번 담겼는지. 여행 전체 기준이라 다른 날에 담은 것도 센다.

    막기 위한 값이 아니라 알려주기 위한 값이다 — 같은 곳을 여러 번 담는 것은
    막지 않는다(TripProvider의 ADD_PLACE 주석 참고).
  */
  const chosenCounts = state.days.flat().reduce<Map<string, number>>((counts, placeId) => {
    counts.set(placeId, (counts.get(placeId) ?? 0) + 1)
    return counts
  }, new Map())

  /*
    당일치기면 고를 일차가 없다. 탭이 하나뿐이면 누를 수 있다는 신호만 주고
    아무것도 바뀌지 않아 오히려 헷갈린다.

    일차가 늘어나면 가로로 넘칠 수 있어 이 줄만 스크롤되게 둔다.

    <b>shrink-0이 없으면 넓은 화면에서 이 줄이 통째로 사라진다.</b>
    overflow-x-auto가 이 요소를 스크롤 컨테이너로 만드는데, 플렉스 항목의
    자동 최소 크기(min-height: auto)는 스크롤 컨테이너에 적용되지 않는다.
    즉 0까지 눌릴 수 있다. 데스크톱에서는 오른쪽 패널 높이가 화면에 고정돼 있고
    아래 장소 목록이 길어서, 줄어들 수 있는 유일한 항목인 이 줄이 먼저 눌렸다.
    모바일은 높이 제한이 없어 증상이 안 보였다.

    <b>overscroll-x-contain</b>: 끝까지 민 제스처가 페이지로 이어지지 않게 막는다.
    없으면 탭을 끝까지 민 손가락이 그대로 화면 전체를 옆으로 민다 — 홈의 주간 예보
    띠에서 겪은 사고이고, 그쪽은 결국 가로로 미는 구조 자체를 걷어냈다.
  */
  function renderDayNav(visibleClass: string) {
    return (
      <nav
        className={`shrink-0 gap-2 overflow-x-auto overscroll-x-contain pb-1 ${totalDays > 1 ? visibleClass : 'hidden'}`}
        aria-label="일차 선택"
      >
        {Array.from({ length: totalDays }, (_, index) => index + 1).map((day) => {
          const count = state.days[day - 1]?.length ?? 0
          const active = day === currentDay
          return (
            <button
              key={day}
              type="button"
              className={`rounded-ui flex h-13 flex-1 cursor-pointer flex-col items-center justify-center gap-0.5 border-0 px-3 press ${
                active ? 'bg-fg' : 'bg-surface shadow-rest'
              }`}
              aria-current={active}
              onClick={() => setCurrentDay(day)}
            >
              <span
                className={`text-sm font-semibold ${active ? 'text-white' : 'text-fg'}`}
              >
                Day {day}
              </span>
              {/* 4일 일정이면 탭이 네 개다. "비어 있음" 같은 긴 문구를 넣으면
                  탭 폭이 좁아졌을 때 두 줄로 접혀 탭 높이를 밀어낸다. */}
              <span
                className={`text-[11.5px] ${active ? 'text-white/60' : 'text-hint'}`}
              >
                {count}곳
              </span>
            </button>
          )
        })}
      </nav>
    )
  }

  return (
    /*
      데스크톱은 화면 높이를 꽉 채우는 앱 셸이다 — 지도가 왼쪽에 고정되고
      오른쪽 편집 패널만 안에서 스크롤한다. 장소를 담고 빼는 동안 지도가 계속
      보여야 "어디를 담았는지"를 놓치지 않는다.

      모바일은 지도를 위에 깔고 그 아래 목록이 이어진다. 화면이 좁아 둘을
      나란히 놓을 수 없다. 컴포넌트는 하나로 두고 클래스로만 갈랐다.
    */
    // 높이 = 화면 − (헤더 3.5rem + 본문 위 2rem + 본문 아래 3rem)
    <div className="flex flex-col gap-0 lg:h-[calc(100svh-8.5rem)] lg:flex-row lg:gap-6">
      {/*
        좁은 화면: 일차 탭 + 지도를 한 묶음으로 위에 붙인다(sticky top-0). 스크롤하면 검색창부터 아래만
        지도 밑으로 지나간다 — 장소를 담는 동안 지도가 화면을 떠나지 않게. 지도는 그만큼 낮게(200px) 둔다.
        모바일 헤더는 sticky가 아니라(Layout 주석) top-0에 붙는다. 바탕을 칠해야 지나가는 목록이 비치지 않고,
        아래 16px 띠가 목록이 묶음 밑으로 사라지는 경계를 흐린다(진단하기 막대의 위쪽 띠와 같은 방식).
        넓은 화면은 예전 그대로 — 지도가 왼쪽 열을 채우고 일차 탭은 오른쪽 패널에 있다.
      */}
      <div className="bg-bg sticky top-0 z-20 flex flex-col gap-2 pt-2 lg:static lg:block lg:min-w-0 lg:flex-1 lg:bg-transparent lg:pt-0">
        {renderDayNav('flex lg:hidden')}
        {/* 편집 중에는 현재 일차만 선으로 잇는다. 다른 날 경로까지 겹치면 읽기 어렵다. */}
        <CourseMap
          places={mapPlaces}
          routes={currentDayRoute}
          onSelect={handleSelect}
          className="max-lg:h-[200px] lg:h-full"
        />
        <span
          className="from-bg to-bg/0 pointer-events-none absolute inset-x-0 top-full h-4 bg-gradient-to-b lg:hidden"
          aria-hidden="true"
        />
      </div>

      {/*
        시안은 시트가 지도를 살짝 덮으며 올라오지만, 그건 지도가 화면 끝까지
        닿아 있을 때 성립한다. 여기는 지도가 여백 안에 둥근 카드로 들어앉아 있어
        겹치면 지도의 아래 모서리만 잘려 보인다. 겹치지 않고 그냥 이어 붙인다.
      */}
      <div className="flex flex-col gap-4 pt-4 lg:w-[400px] lg:flex-none lg:overflow-y-auto lg:pt-0">
        <header className="flex flex-wrap items-baseline justify-between gap-2">
          <h1 className="text-fg text-xl font-bold tracking-tight">코스 편집</h1>
          <p className="text-[13px]">
            {formatKoreanDate(plan.startDate)}부터 {formatDuration(plan.nights)}
          </p>
        </header>

        {/* 넓은 화면은 일차 탭이 오른쪽 패널에 선다. 좁은 화면은 지도 위(위 sticky 묶음)에 있다 */}
        {renderDayNav('hidden lg:flex')}

        {/*
          ■ 장소 추가가 코스 <b>위</b>에 선다 (2026-09-14)

          예전에는 코스 목록 아래였다. 그러면 장소를 담을 때마다 위의 목록이 한 줄씩 자라
          <b>검색창이 밀려 내려갔다</b> — 방금 누른 자리에 손가락을 두고 다음 곳을 담으려 하면
          그 자리에 다른 줄이 와 있었다. 검색창 위에는 이제 늘어나는 것이 없다.
        */}
        <section>
          <h2 className="text-fg mb-2.5 text-sm font-semibold">장소 추가</h2>

          {/*
            검색창. 지역 전체를 늘어놓지 않는 대신 여기로 찾는다 — 경주만 621곳이라
            목록으로는 훑을 수 없고, 지역이 늘면 더 그렇다.

            type="search"인 이유: 모바일 키보드에 "검색" 키가 서고, 브라우저가 지우기
            버튼을 붙여 준다. 우리가 만들지 않아도 되는 것을 만들지 않는다.
          */}
          <label className="mb-2.5 block">
            <span className="sr-only">장소 검색</span>
            <input
              type="search"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              placeholder="가고 싶은 곳을 검색해 보세요"
              className={TEXT_INPUT}
              autoComplete="off"
            />
          </label>

          {load.phase === 'loading' && <p className={NOTICE}>불러오는 중…</p>}
          {load.phase === 'error' && (
            <p className={`${NOTICE} text-crowded-deep whitespace-pre-line`}>{load.message}</p>
          )}

          {load.phase === 'loaded' && places.length === 0 && keyword.trim() && (
            <p className={NOTICE}>'{keyword}'로 찾은 곳이 없어요.</p>
          )}

          {/*
            ■ 검색 전: 추천 장소(3곳 + 더 보기) → 찜한 장소(접힘) → 설문 추천 입구

            칩을 다 펼쳐 두면 아래 코스 목록이 첫 화면 밖으로 밀려나, 담은 결과가 안 보인다.
            추천은 몇 곳만 먼저 보이고, 찜은 제목만 선다.

            <p>설문 추천 입구는 ⚠️ <b>코스가 비어 있을 때만</b> 보인다 — 설문 추천은 코스를
            새로 만들어 통째로 갈아 끼우므로, 이미 담기 시작한 사람을 보내면 담은 것을 잃는다.
          */}
          {!keyword.trim() && picks.length > 0 && (
            <PlaceChips
              title="추천 장소"
              places={picks}
              addedIds={currentDayPlaceIds}
              onToggle={togglePlace}
              previewCount={PICK_PREVIEW_COUNT}
            />
          )}

          {/*
            찜한 장소 (2026-09-15). 로그인 회원만, <b>이 코스의 지역에 든 찜만</b> 세운다 —
            검색이 지역 안으로 닫혀 있어 다른 지역 장소를 담으면 진단·교체가 엇갈린다.
            찜 목록은 FavoriteProvider가 이미 들고 있어 따로 부르지 않는다.
            추천 칩과 같은 곳이 겹쳐도 체크 표시가 같은 값을 보므로 어긋나지 않는다.
          */}
          {!keyword.trim() && favoritePlaces.length > 0 && (
            <PlaceChips
              title="찜한 장소"
              places={favoritePlaces}
              addedIds={currentDayPlaceIds}
              onToggle={togglePlace}
              previewCount={0}
            />
          )}

          {!keyword.trim() && totalCount === 0 && (
            <p className="text-hint m-0 text-[12.5px] leading-[1.6] break-keep">
              어디 갈지 막막하다면{' '}
              <Link
                to="/recommend"
                className="touch-hitbox text-brand-deep font-semibold no-underline hover:underline"
              >
                설문으로 코스 추천받기 →
              </Link>
            </p>
          )}

          {load.phase === 'loaded' && places.length > 0 && keyword && (
            <ul className="flex flex-col gap-2">
              {places.map((place) => {
                /*
                  이미 담았어도 버튼은 그대로 둔다. 아침에 들렀다 저녁에 다시 오는 곳,
                  이틀 연속 가는 카페처럼 다시 담을 이유가 실제로 있다.

                  대신 몇 번 담겼는지는 알려준다. 버튼만 있고 아무 표시가 없으면
                  이미 담은 줄 모르고 또 누르게 된다 — 막지는 않되 알려는 준다.
                */
                const addedCount = chosenCounts.get(place.id) ?? 0
                return (
                  <li
                    key={place.id}
                    className={`${CARD} flex items-center gap-2.5 px-3 py-2.75`}
                  >
                    <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <button
                        type="button"
                        className="press text-fg hover:text-brand-deep min-w-0 cursor-pointer truncate border-0 bg-transparent p-0 text-left text-[14.5px] font-semibold"
                        onClick={() => setDetail(place)}
                        aria-label={`${place.name} 상세보기`}
                      >
                        {place.name}
                      </button>
                      <span className="text-hint text-xs">{place.categoryName}</span>
                    </div>
                    {addedCount > 0 && (
                      <span className="text-hint flex-none text-[12.5px] whitespace-nowrap">
                        {addedCount > 1 ? `${addedCount}번 담김` : '담김'}
                      </span>
                    )}
                    <button
                      type="button"
                      className={`${CHIP_BUTTON} flex-none`}
                      onClick={() => addPlace(currentDay, place.id)}
                    >
                      추가
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
        </section>

        <section className="pb-2">
          <div className="mb-2.5 flex items-baseline justify-between">
            <h2 className="text-fg text-sm font-semibold">
              Day {currentDay} 코스
            </h2>
            <span className="text-hint text-[12.5px]">
              {currentDayPlaceIds.length > 0 ? `${currentDayPlaceIds.length}곳` : '장소 없음'}
            </span>
          </div>

          {currentDayPlaceIds.length === 0 ? (
            <p className="border-line rounded-card border border-dashed p-6 text-center text-[13.5px] leading-[1.6]">
              아직 이 날 장소가 없어요.
              <br />
              위에서 가고 싶은 곳을 검색해 보세요.
            </p>
          ) : (
            <ol className="flex flex-col gap-2">
              {currentDayPlaceIds.map((placeId, index) => {
                const place = placesById.get(placeId)
                return (
                  <li
                    key={slotKeys[index]}
                    /*
                      끌리는 줄은 살짝 떠오르고 손가락을 따라간다. transform이라
                      다른 줄의 자리를 밀지 않는다 — 자리 바꿈은 목록 자체가 이미 했다.
                      z는 떠오른 줄이 이웃 카드 그림자에 덮이지 않게 한다.
                    */
                    style={
                      dragging === index
                        ? { transform: `translateY(${offsetY}px)`, zIndex: 10 }
                        : undefined
                    }
                    className={`${CARD} relative flex items-center gap-3 py-3 pr-3 pl-1 ${
                      dragging === index ? 'shadow-raised' : 'transition-transform'
                    }`}
                  >
                    {/*
                      끌기 손잡이. <b>줄 전체가 아니라 여기서만</b> 잡힌다 —
                      줄 전체를 잡히게 하면 목록 위에서 화면을 세로로 못 내린다.

                      버튼인 이유: 키보드 초점을 받아야 한다. 위/아래 버튼을 없앤 대신
                      여기에 초점을 두고 ↑/↓로 옮길 수 있다.
                    */}
                    <button
                      type="button"
                      data-drag-handle
                      /*
                        손잡이는 좁고, 오른쪽 간격을 음수로 당긴다.

                        손잡이가 생기면서 <b>번호 원이 오른쪽으로 밀려</b> 줄 왼쪽이 허전해졌다.
                        줄 전체의 gap을 줄이면 이름·분류 쪽 간격까지 좁아지므로,
                        여기만 -mr로 당겨 번호를 원래 자리에 가깝게 되돌린다.

                        w-6이어도 h-9이라 <b>누를 면적은 충분하다</b> — 좁아진 것은 폭뿐이다.
                      */
                      /*
                        ⚠️ press를 붙이지 않는다. 이건 누르는 버튼이 아니라 <b>끄는 손잡이</b>다 —
                        누른 채로 끌고 있는데 3% 줄어들면 손가락 밑에서 흔들리는 것으로 읽힌다.
                        눌림 반응이 필요한 곳은 "눌렀다 뗀다"가 한 동작인 자리다.
                      */
                      className="text-hint hover:text-fg hover:bg-bg -mr-1 grid h-9 w-6 flex-none cursor-grab place-items-center rounded-[9px] bg-transparent transition-colors active:cursor-grabbing"
                      aria-label={`${place?.name ?? ''} 순서 바꾸기. 끌어서 옮기거나 위아래 화살표를 누르세요`}
                      {...handleProps(index)}
                    >
                      <svg width="12" height="16" viewBox="0 0 12 16" aria-hidden="true">
                        {[4, 8, 12].map((y) => (
                          <g key={y} fill="currentColor">
                            <circle cx="3.5" cy={y} r="1.3" />
                            <circle cx="8.5" cy={y} r="1.3" />
                          </g>
                        ))}
                      </svg>
                    </button>
                    <span className="bg-brand grid h-7 w-7 flex-none place-items-center rounded-full font-mono text-[13px] font-semibold text-fg">
                      {index + 1}
                    </span>
                    <div className="flex min-w-0 flex-col gap-0.5">
                      {place ? (
                        <button
                          type="button"
                          className="press text-fg hover:text-brand-deep min-w-0 cursor-pointer truncate border-0 bg-transparent p-0 text-left text-[15px] font-semibold"
                          onClick={() => setDetail(place)}
                          aria-label={`${place.name} 상세보기`}
                        >
                          {place.name}
                        </button>
                      ) : (
                        <span className="text-fg truncate text-[15px] font-semibold">{placeId}</span>
                      )}
                      <span className="text-hint text-[12.5px]">
                        {place?.categoryName ?? ''}
                      </span>
                    </div>
                    <span className="ml-auto flex flex-none items-center">
                      <button
                        type="button"
                        className={`${ICON_BUTTON} hover:bg-crowded-tint hover:text-crowded`}
                        onClick={() => removePlace(currentDay, index)}
                        aria-label={`${place?.name ?? ''} 빼기`}
                      >
                        ✕
                      </button>
                    </span>
                  </li>
                )
              })}
            </ol>
          )}
        </section>

        {/*
          목록이 길어 스크롤이 생기므로 버튼을 아래에 붙여둔다.
          끝까지 내려야 진단 버튼을 만나는 구조면 다 담고도 뭘 해야 할지 모른다.
        */}
        {/* 아래 고정 막대를 걷어내서 이제 어느 폭에서나 바닥에 붙는다. */}
        {/* z-30 — 진단 화면과 같은 이유다. 값이 없으면 지도와 겹치는 구간에서 뒤로 숨는다 */}
        {/*
          ■ 막대는 <b>불투명한 면</b>이고, 페이드는 그 위에 따로 얹는다 (2026-08-31 고침)

          예전에는 막대 자체가 그라데이션이었다(<code>from-bg/0 to-bg to-[30%]</code>).
          그런데 <b>불투명해지는 지점이 안내 문구보다 아래</b>라, "Day 2에 장소를 담아주세요"가
          아직 투명한 구간에 놓였다 — 뒤로 지나가는 후보 카드가 글자를 뚫고 보였다.

          <p>비율(30%)을 만지는 것으로는 못 고친다. 막대 높이가 안내 문구의 유무에 따라
          달라지므로, 어떤 값을 골라도 한쪽 상태에서는 어긋난다.

          <p>둘을 갈랐다. 막대는 <code>bg-bg</code>로 완전히 덮고, 목록이 사라지는 느낌은
          <b>막대 위에 붙는 32px 띠</b>가 맡는다. 글자가 놓이는 자리에는 언제나 불투명한
          바탕이 있고, 페이드는 내용이 없는 구간에서만 일어난다.
        */}
        <div className="bg-bg sticky bottom-0 z-30 mt-auto pt-3.5 pb-5">
          <span
            className="from-bg/0 to-bg pointer-events-none absolute inset-x-0 bottom-full h-8 bg-gradient-to-b"
            aria-hidden="true"
          />
          {!allDaysFilled && emptyDays.length > 0 && (
            <p className="mb-2.5 text-center text-[13px]">
              {emptyDays.map((day) => `Day ${day}`).join(', ')}에 장소를 담아주세요.
            </p>
          )}
          <button
            type="button"
            className={PRIMARY_BUTTON}
            disabled={!allDaysFilled}
            onClick={() => {
              // 지금 코스를 원안으로 찍는다. 이후 교체해도 이 시점 코스와 비교할 수 있다.
              markBaseline()
              navigate('/diagnosis')
            }}
          >
            코스 진단하기 · {totalCount}곳
          </button>
          <p className="text-hint mt-2.5 text-center text-xs">
            날짜별 예상 혼잡을 한 번에 계산해요
          </p>
        </div>
      </div>

      {detail && (
        <PlaceDetailSheet
          placeId={detail.id}
          placeName={detail.name}
          categoryName={detail.categoryName}
          imageUrl={detail.imageUrl}
          onClose={() => setDetail(null)}
        />
      )}
    </div>
  )
}
