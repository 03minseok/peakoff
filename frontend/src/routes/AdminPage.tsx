import { useEffect, useState } from 'react'
import { ApiRequestError, fetchAdminSummary, fetchQuotas } from '../services/api'
import type {
  AdminBucket,
  AdminDailyCount,
  AdminPlaceCount,
  AdminRegionDistribution,
  AdminSummary,
  QuotaSummary,
} from '../types/api'
import { isOpenRegion, regionNameOf, regionOptions } from '../constants/regions'
import { NotFoundPage } from './NotFoundPage'

/**
 * 관리자 페이지 — 추천이 <b>정말 분산되는지</b>, 사용자가 <b>실제로 바꾸는지</b>, 진단이
 * <b>얼마나 매겨지는지</b>를 최근 N일 사용 기록으로 본다(2026-09-16).
 *
 * <h3>감시용이지 조정용이 아니다</h3>
 * "자주 뜨는 곳"을 보고 그곳을 더 밀면 2차 쏠림이다. 이 화면의 숫자는 분산 장치(가중 무작위·
 * 자리 보장·발견 슬롯)가 <b>일하고 있는지 확인</b>하는 계기판이고, 그 문장을 머리에 박아 둔다.
 *
 * <h3>누가 보나</h3>
 * ⚠️ <b>공모전 심사 기간에는 로그인 없이 누구나</b> (2026-09-19, 사용자 결정). 심사위원은 URL로만
 * 들어오는데 기능설명서가 이 화면을 설명하고 있어서다. 그 사실을 화면 맨 위 안내가 말한다.
 * 실제 운영에서는 서버 허용목록({@code PEAKOFF_ADMIN_EMAILS}) 계정만 — 그때 서버가 404로
 * 답하면 이 화면도 404를 그린다({@code forbidden} 분기를 남겨 둔 이유).
 *
 * <h3>{@code /data}와 다른 점</h3>
 * 저쪽은 <b>값을 정한 근거</b>(기록·측정일)를 심사위원에게 설명하는 곳이고, 여기는
 * <b>지금 쌓이는 기록</b>을 팀이 읽는 곳이다. 숫자 하나도 여기서 정해지지 않는다.
 *
 * <h3>읽는 순서 (2026-09-17)</h3>
 * 한눈 요약 → 일별 추이 → 분산(전체 · 지역별) → 전환 → 커버리지 → 사용량. 넓은 화면에서는
 * 아래 다섯 절이 두 열로 선다(왼쪽 장소 교체 · 커버리지 / 오른쪽 날짜 이동 · 재배치 · 사용량 —
 * 높이를 맞춘 배치다). 유효 장소 수(1/HHI)를 포함해 <b>값은 전부 서버가 센다.</b>
 *
 * <h3>다듬은 것 (2026-09-20)</h3>
 * 한눈 요약 네 칸만 크게(아래 타일과 같은 값이라 크기로 요약과 내역을 가른다) · 홀수 타일의 마지막은
 * 두 칸 · 첫 로딩은 뼈대, 기간을 바꿀 때는 옛 값을 흐리게 남김 · 오류에 "다시 불러오기" · 빈 기간 안내 ·
 * 상태 목록에서 서버 enum 글자를 걷음 · "4/18"에 "고름 / 뜸" 머리 · 한글이 섞인 줄에서 고정폭을 걷음.
 */

const PERIODS = [7, 30, 90] as const
const DEFAULT_DAYS = 30

const KICKER = 'text-brand-deep m-0 text-[11px] font-semibold tracking-[0.14em]'
const SECTION_TITLE = 'text-fg m-0 text-[17px] font-bold tracking-[-0.02em]'
const LEAD = 'text-muted m-0 text-[13px] leading-[1.65]'
const CARD = 'bg-surface shadow-rest rounded-card'
/**
 * 타일 격자. 두 열인데 타일이 홀수면 <b>마지막 하나가 두 칸을 다 쓴다</b> — 안 그러면 오른쪽 아래에
 * 빈 칸이 하나 남아, 아직 안 온 값이 있는 것처럼 읽힌다(분산 절이 타일 일곱 개였다).
 */
const TILES = 'grid grid-cols-2 gap-2.5 [&>*:last-child:nth-child(odd)]:col-span-2'
/** 카드 안 작은 제목. 목록 · 표 조각이 같이 쓴다 */
const CARD_TITLE = 'text-fg m-0 text-[13px] font-semibold'

/** 상태 코드를 읽는 말로. 서버 enum과 짝이고, 모르는 값은 코드 그대로 선다 */
const STATUS_LABEL: Record<string, string> = {
  RECOMMENDED: '추천함',
  ALREADY_QUIET: '이미 한적',
  NO_VALID_CANDIDATE: '후보 없음',
  NO_MEANINGFUL_IMPROVEMENT: '개선폭 부족',
  ALL_CANDIDATES_IN_COURSE: '전부 코스에 있음',
  ORIGIN_NOT_FORECASTED: '원래 자리 예측 없음',
  CURRENT_BEST: '선택일이 최선',
  MARGINAL: '차이 작음',
  INSUFFICIENT_DATA: '자료 부족',
  OK: '답함',
  OFF_TOPIC: '여행 질문 아님',
  TOO_FAR: '창 밖 기간',
  UNSUPPORTED: '못 가리는 조건',
  UNAVAILABLE: '챗봇 쉼',
}

const SOURCE_LABEL: Record<string, string> = {
  RELATED: '연관 관광지',
  REGIONAL_FALLBACK: '지역 후보',
  DISCOVERY: '발견 슬롯',
}

type LoadState =
  | { phase: 'loading' }
  /** stale: 다른 기간을 받아 오는 중이라 지금 보이는 값이 옛 기간 것이다 */
  | { phase: 'loaded'; summary: AdminSummary; stale?: boolean }
  | { phase: 'forbidden' }
  | { phase: 'error'; message: string }

export function AdminPage() {
  const [days, setDays] = useState<number>(DEFAULT_DAYS)
  const [load, setLoad] = useState<LoadState>({ phase: 'loading' })
  const [quota, setQuota] = useState<QuotaSummary | null>(null)
  /** "다시 불러오기"를 누른 횟수. 값 자체는 뜻이 없고, 바뀌면 같은 기간을 다시 받는다 */
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    /*
     * 기간을 바꿀 때 화면을 비우지 않는다. 이미 받은 값이 있으면 흐리게 남겨 두고 새 값이 오면
     * 갈아 끼운다 — 통째로 뼈대로 돌아가면 칩을 누를 때마다 페이지 길이가 출렁인다.
     * 진단 화면의 'refreshing'과 같은 생각이다.
     */
    setLoad((prev) =>
      prev.phase === 'loaded' ? { phase: 'loaded', summary: prev.summary, stale: true } : { phase: 'loading' },
    )
    fetchAdminSummary(days, controller.signal)
      .then((summary) => setLoad({ phase: 'loaded', summary }))
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === 'AbortError') {
          return
        }
        if (error instanceof ApiRequestError && error.code === 'NOT_FOUND') {
          setLoad({ phase: 'forbidden' })
          return
        }
        setLoad({
          phase: 'error',
          message: error instanceof ApiRequestError ? error.message : '통계를 불러오지 못했어요.',
        })
      })
    return () => controller.abort()
  }, [days, attempt])

  useEffect(() => {
    const controller = new AbortController()
    fetchQuotas(controller.signal).then(setQuota).catch(() => setQuota(null))
    return () => controller.abort()
  }, [])

  // 운영에서 다시 잠그면 서버가 404로 답한다 — 그때는 화면도 404다.
  if (load.phase === 'forbidden') {
    return <NotFoundPage />
  }

  return (
    <div className="mx-auto flex w-full max-w-[720px] flex-col gap-7 pb-4 lg:max-w-[1080px]">
      <header className="flex flex-col gap-2 pt-1">
        {/*
          심사 기간 공개 안내(2026-09-19, 사용자 결정). 화면 맨 위에 둔다 — 로그인 없이 열린 관리자
          화면은 설명이 없으면 실수로 읽힌다. 경고가 아니라 알림이라 붐빔·앰버가 아니라 브랜드 톤이다.
        */}
        <p className="border-brand-soft bg-brand-tint text-fg m-0 mb-2 rounded-[12px] border px-3.5 py-2.5 text-[13px] leading-[1.6]">
          <strong className="text-brand-deep font-semibold">심사를 위해 공개 중인 화면입니다.</strong>{' '}
          현재는 공모전 심사를 위해 로그인 없이 누구나 볼 수 있도록 열어 두었으며, 실제 서비스 운영
          시에는 관리자 계정만 접속할 수 있도록 제한할 예정입니다.
        </p>
        <p className={KICKER}>ADMIN</p>
        <h1 className="text-fg m-0 text-[24px] font-bold tracking-[-0.025em]">
          추천이 분산되고 있는가
        </h1>
        <p className={LEAD}>
          최근 사용 기록으로 분산 장치가 일하는지, 사용자가 실제로 바꾸는지, 진단이 얼마나 매겨지는지를
          봅니다. <strong className="text-fg font-semibold">감시용이지 추천을 조정하는 도구가 아닙니다</strong>
          {' '}— 자주 뜨는 곳을 더 밀면 2차 쏠림이 됩니다. 기록은 익명이고 공사 원값은 담지 않습니다.
        </p>
      </header>

      {/*
        지역 서비스 상태. <b>기간 칩 위에 둔다</b>(2026-09-20, 사용자 결정) — 기간과 무관한 "지금" 값이고,
        지역 목록에 여수가 왜 없는지 확인하러 온 사람이 페이지 맨 아래(진단 커버리지 절)까지 내려가야 했다.
        집계를 기다리지 않는다 — 앱이 뜰 때 받은 지역 목록만 읽는다.
      */}
      <RegionServiceCard />

      {/*
        기간 칩. 손가락이 닿는 자리라 높이 40px — 36px은 390px 화면에서 옆 칩을 같이 누르게 된다.
        기록 건수는 칩과 같은 줄에 두되 좁으면 아래로 내려간다(flex-wrap) — 잘리지 않는다.
      */}
      <div className="flex flex-wrap items-center gap-x-2 gap-y-2" role="group" aria-label="집계 기간">
        {PERIODS.map((period) => (
          <button
            key={period}
            type="button"
            aria-pressed={days === period}
            onClick={() => setDays(period)}
            className={`press rounded-chip min-h-10 cursor-pointer border px-4 text-[13px] font-semibold transition-colors ${
              days === period
                ? 'border-brand-soft bg-brand-tint text-brand-deep'
                : 'border-line bg-surface text-fg hover:border-brand-soft'
            }`}
          >
            최근 {period}일
          </button>
        ))}
        {load.phase === 'loaded' && (
          <span className="text-hint ml-auto text-[12px]">
            기록 <span className="text-muted font-mono">{load.summary.period.eventCount.toLocaleString()}</span>건
          </span>
        )}
      </div>

      {load.phase === 'loading' && <LoadingSkeleton />}
      {load.phase === 'error' && (
        <div className={`${CARD} flex flex-col items-center gap-3 p-5 text-center`} role="alert">
          <p className="text-crowded-deep m-0 text-[13px] leading-[1.6] whitespace-pre-line">{load.message}</p>
          <button
            type="button"
            onClick={() => setAttempt((n) => n + 1)}
            className="press rounded-chip border-line bg-surface text-fg hover:border-brand-soft min-h-10 cursor-pointer border px-4 text-[13px] font-semibold transition-colors"
          >
            다시 불러오기
          </button>
        </div>
      )}

      {load.phase === 'loaded' && load.summary.period.eventCount === 0 && (
        <p className={`${CARD} text-muted m-0 p-4 text-center text-[13px] leading-[1.6]`}>
          이 기간에는 쌓인 기록이 없어요. 기간을 넓혀 보세요.
        </p>
      )}

      {load.phase === 'loaded' && (
        <div
          className={`flex flex-col gap-9 transition-opacity duration-200 ${load.stale ? 'opacity-55' : ''}`}
          aria-busy={load.stale === true}
        >
          <Overview summary={load.summary} />
          <TrendSection daily={load.summary.daily} />
          <DistributionSection summary={load.summary} />
          {/* 장소 교체 절이 가장 길다. 줄을 맞춘 격자로 두면 그 옆이 비어서 열 둘로 쌓는다 */}
          {/*
            넓은 화면의 두 열. 한동안 왼쪽에 장소 교체 하나, 오른쪽에 넷을 쌓아 <b>왼쪽 아래가 페이지
            절반쯤 비었다</b>(2026-09-20 실물 확인). 진단 커버리지를 왼쪽으로 옮겨 두 열 높이를 맞춘다.

            좁은 화면의 읽는 순서(전환 → 재배치 → 커버리지 → 사용량)는 그대로다 — 열 상자를
            {@code contents}로 풀고 절마다 {@code order}를 준다. 넓은 화면에서는 열 상자가 살아나
            order가 제 열 안에서만 뜻을 갖는다.
          */}
          <div className="flex flex-col gap-9 lg:flex-row lg:items-start lg:gap-x-6">
            <div className="contents min-w-0 flex-1 flex-col gap-9 lg:flex">
              <div className="order-1 min-w-0"><PlaceOffSection summary={load.summary} /></div>
              <div className="order-4 min-w-0"><DiagnosisSection summary={load.summary} /></div>
            </div>
            <div className="contents min-w-0 flex-1 flex-col gap-9 lg:flex">
              <div className="order-2 min-w-0"><TimeOffSection summary={load.summary} /></div>
              <div className="order-3 min-w-0"><RescheduleSection summary={load.summary} /></div>
              <div className="order-5 min-w-0"><UsageSection summary={load.summary} quota={quota} /></div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

/* ──────────────────────────────────────────────────────────────
   절
   ────────────────────────────────────────────────────────────── */

/** 맨 위 한 줄. 아래 절들의 머리 값만 다시 세운 것이고 새로 세는 값은 없다 */
function Overview({ summary }: { summary: AdminSummary }) {
  const d = summary.distribution
  return (
    <div className={`${TILES} lg:grid-cols-4`}>
      <Tile
        lead
        label="코스 진단"
        value={num(summary.diagnosis.count)}
        unit="회"
        note={`매겨진 칸 ${pct(summary.diagnosis.diagnosedRate)}`}
      />
      <Tile
        lead
        label="추천 카드 노출"
        value={num(d.shownCards)}
        unit="장"
        note={`서로 다른 장소 ${num(d.distinctPlaces)}곳`}
      />
      <Tile
        lead
        label="유효 장소 수"
        value={places(d.effectivePlaces)}
        unit="곳"
        note="노출이 사실상 몇 곳에 고르게 퍼진 셈인가 (1/HHI)"
      />
      <Tile
        lead
        label="실제로 장소를 바꿈"
        value={num(summary.placeOff.accepted)}
        unit="회"
        note={`날짜를 옮긴 것은 ${num(summary.timeOff.accepted)}회`}
      />
    </div>
  )
}

type TrendField = keyof Omit<AdminDailyCount, 'date'>

const TREND_ROWS: { field: TrendField; label: string; unit: string }[] = [
  { field: 'diagnosed', label: '코스 진단', unit: '회' },
  { field: 'shownCards', label: '추천 카드 노출', unit: '장' },
  { field: 'placeOffAccepted', label: '장소를 바꿈', unit: '회' },
  { field: 'timeOffAccepted', label: '여행 날짜를 옮김', unit: '회' },
  { field: 'rescheduleAccepted', label: '기간 안에서 옮김 · 교체', unit: '회' },
]

/**
 * 일별 추이. 다섯 지표는 크기가 달라(노출 수백 · 수락 한 자리) <b>한 축에 겹치지 않고</b> 지표마다
 * 제 눈금의 막대 줄을 따로 둔다. 날짜 축은 모두 같아 세로로 같은 날이 맞는다.
 */
function TrendSection({ daily }: { daily: AdminDailyCount[] }) {
  return (
    <Section
      kicker="TREND"
      title="일별 추이"
      lead="기록이 없는 날도 빈 칸으로 선다. 막대 높이는 지표마다 제 최댓값 기준이라 줄끼리 높이를 견주지 않는다."
    >
      <div className={`${CARD} flex flex-col gap-4 p-4`}>
        {TREND_ROWS.map((row) => (
          <TrendRow key={row.field} daily={daily} {...row} />
        ))}
        {daily.length > 0 && (
          <div className="text-hint flex justify-between font-mono text-[11px]">
            <span>{shortDate(daily[0].date)}</span>
            <span>{shortDate(daily[daily.length - 1].date)}</span>
          </div>
        )}
      </div>
    </Section>
  )
}

function TrendRow({
  daily,
  field,
  label,
  unit,
}: {
  daily: AdminDailyCount[]
  field: TrendField
  label: string
  unit: string
}) {
  const [focused, setFocused] = useState<number | null>(null)
  const total = daily.reduce((sum, day) => sum + day[field], 0)
  const max = daily.reduce((top, day) => Math.max(top, day[field]), 0)
  const shown = focused === null ? null : daily[focused]
  // 90일이면 막대가 가늘어져 사이 틈을 줄인다
  const gap = daily.length > 45 ? 'gap-px' : 'gap-0.5'
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-3 text-[13px]">
        <span className="text-fg font-medium">{label}</span>
        <span className="text-muted text-[12px] tabular-nums">
          {shown
            ? `${shortDate(shown.date)} · ${num(shown[field])}${unit}`
            : `합계 ${num(total)}${unit} · 하루 최대 ${num(max)}${unit}`}
        </span>
      </div>
      <div
        className={`border-line flex h-12 items-end border-b ${gap}`}
        role="img"
        aria-label={`${label} 일별 막대. 합계 ${total}${unit}, 하루 최대 ${max}${unit}`}
        onMouseLeave={() => setFocused(null)}
      >
        {daily.map((day, index) => {
          const value = day[field]
          // 0이 아닌 날은 아무리 작아도 보이게 바닥을 둔다 — 1회와 0회는 다른 날이다
          const height = max === 0 || value === 0 ? 0 : Math.max(6, Math.round((value / max) * 100))
          return (
            <div
              key={day.date}
              className="flex h-full min-w-0 flex-1 items-end justify-center"
              onMouseEnter={() => setFocused(index)}
              onClick={() => setFocused(index)}
            >
              {/* 7일처럼 날이 적으면 칸이 넓다. 막대는 가늘게 두고 칸 전체가 손 닿는 자리다 */}
              <div
                className={`w-full max-w-4 rounded-t-[3px] ${focused === index ? 'bg-brand-deep' : 'bg-brand'}`}
                style={{ height: `${height}%` }}
              />
            </div>
          )
        })}
      </div>
    </div>
  )
}

function DistributionSection({ summary }: { summary: AdminSummary }) {
  const d = summary.distribution
  return (
    <Section kicker="DISTRIBUTION" title="추천 분산" lead="PLACE OFF에 뜬 카드가 몇 곳에 얼마나 몰렸는가. 같은 곳으로 모두를 보내지 않는다는 주장의 실측이다.">
      <div className="grid gap-2.5 lg:grid-cols-2 lg:items-start lg:gap-x-6">
        <div className="flex flex-col gap-2.5">
          <div className={TILES}>
            <Tile label="뜬 카드" value={num(d.shownCards)} unit="장" />
            <Tile label="서로 다른 장소" value={num(d.distinctPlaces)} unit="곳" />
            <Tile
              label="집중도 (HHI)"
              value={d.hhi === null ? '—' : d.hhi.toFixed(3)}
              note="1이면 한 곳만 떴고, 고르게 퍼질수록 0에 가깝다"
            />
            <Tile
              label="유효 장소 수"
              value={places(d.effectivePlaces)}
              unit="곳"
              note="1/HHI. 서로 다른 장소 수에 가까울수록 고르다"
            />
            <Tile label="가장 자주 뜬 한 곳" value={pct(d.topShare)} note="전체 노출에서 차지한 비율" />
            <Tile label="발견 슬롯이 뜬 비율" value={pct(d.discoveryShare)} note="예측 없는 작은 곳 (2+1)" />
            <Tile label="발견 카드 선택률" value={pct(d.discoveryAccept)} note="발견 노출 대비" />
          </div>
          <RegionDistributionList rows={d.byRegion} />
        </div>
        <RankedList title="노출 상위 장소" rows={d.topPlaces} empty="아직 뜬 카드가 없어요" />
      </div>
    </Section>
  )
}

/**
 * 지역별 분산. 표가 아니라 줄 목록이다 — 390px에서 칸 다섯 개짜리 표는 옆으로 밀어야 하는데
 * 이 서비스는 가로로 미는 상자를 두지 않는다.
 */
function RegionDistributionList({ rows }: { rows: AdminRegionDistribution[] }) {
  return (
    <div className={`${CARD} flex flex-col gap-2 p-4`}>
      <p className={CARD_TITLE}>지역별 분산</p>
      <p className="text-hint m-0 text-[11.5px] leading-[1.5]">
        지역마다 후보 수가 달라 전체 값 하나로는 한 지역의 쏠림이 묻힌다. 같은 자로 지역마다 다시 잰다.
      </p>
      {rows.length === 0 ? (
        <p className="text-hint m-0 text-[12.5px]">아직 뜬 카드가 없어요</p>
      ) : (
        <ul className="m-0 flex list-none flex-col p-0">
          {rows.map((row) => (
            <li
              key={row.region}
              className="border-line flex flex-col gap-0.5 border-t py-2 first:border-t-0 first:pt-0 last:pb-0"
            >
              <div className="flex items-baseline justify-between gap-3 text-[13px]">
                <span className="text-fg font-medium">{regionNameOf(row.region) || row.region}</span>
                <span className="text-fg text-[12.5px] tabular-nums">
                  유효 {places(row.effectivePlaces)}곳
                  <span className="text-hint"> / {num(row.distinctPlaces)}곳</span>
                </span>
              </div>
              <p className="text-muted m-0 text-[12px] leading-[1.55]">
                카드 {num(row.shownCards)}장 · HHI {row.hhi === null ? '—' : row.hhi.toFixed(3)} · 바꿈{' '}
                {num(row.accepted)}회
                {row.topPlace && ` · 최다 노출 ${row.topPlace} ${pct(row.topShare)}`}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function PlaceOffSection({ summary }: { summary: AdminSummary }) {
  const p = summary.placeOff
  return (
    <Section kicker="PLACE OFF" title="장소 교체 전환" lead="시트가 열려 답이 나간 뒤, 실제로 자리를 바꾼 비율. 추천할 것이 없던 이유도 함께 센다.">
      <div className={TILES}>
        <Tile label="시트 열림" value={num(p.opened)} unit="회" />
        <Tile label="추천이 있던 답" value={num(p.recommended)} unit="회" />
        <Tile label="자리를 바꿈" value={num(p.accepted)} unit="회" />
        <Tile label="수락률" value={pct(p.acceptRate)} note="바꿈 ÷ 추천이 있던 답" />
      </div>
      <StatusList title="답의 상태" counts={p.statusCounts} total={p.opened} />
      <div className="grid gap-2.5 sm:grid-cols-2">
        <BucketTable title="출처별" rows={p.bySource} labelOf={(key) => SOURCE_LABEL[key] ?? key} />
        <BucketTable title="카드 자리별" rows={p.byPosition} labelOf={(key) => `${key}번째`} />
      </div>
      <RankedList title="자주 교체된 원래 자리" rows={p.topOrigins} empty="아직 바꾼 자리가 없어요" />
    </Section>
  )
}

function TimeOffSection({ summary }: { summary: AdminSummary }) {
  const t = summary.timeOff
  return (
    <Section kicker="TIME OFF" title="날짜 이동 전환" lead="더 한적한 날이 있다고 답한 뒤, 실제로 여행 날짜를 통째로 옮긴 비율.">
      <div className={TILES}>
        <Tile label="답이 나감" value={num(t.opened)} unit="회" />
        <Tile label="더 나은 날 있음" value={num(t.recommended)} unit="회" />
        <Tile label="날짜를 옮김" value={num(t.accepted)} unit="회" />
        <Tile label="수락률" value={pct(t.acceptRate)} note="옮김 ÷ 더 나은 날 있음" />
        <Tile label="평균 이동" value={t.avgDayShift === null ? '—' : t.avgDayShift.toFixed(1)} unit="일" />
        <Tile
          label="권했을 때 평균 개선폭"
          value={t.avgImprovement === null ? '—' : `+${t.avgImprovement.toFixed(1)}`}
          note="코스 한적도 평균의 차이 (파생값)"
        />
      </div>
      <StatusList title="답의 상태" counts={t.statusCounts} total={t.opened} />
    </Section>
  )
}

const KIND_LABEL: Record<string, string> = { MOVE: '옮기기', SWAP: '교체하기' }

function RescheduleSection({ summary }: { summary: AdminSummary }) {
  const r = summary.reschedule
  return (
    <Section
      kicker="RESCHEDULE"
      title="기간 안 날짜 재배치"
      lead="여행 기간은 두고 장소 하나만 다른 날로 보내는 제안. 진단 화면이 뜰 때마다 저절로 받아 오므로 노출이 헤프다 — 수락률을 장소 교체와 나란히 견주지 않는다."
    >
      <div className={TILES}>
        <Tile label="제안이 실린 답" value={num(r.answers)} unit="회" />
        <Tile label="뜬 티켓" value={num(r.shown)} unit="장" note="옮기기 + 교체하기" />
        <Tile label="누른 티켓" value={num(r.accepted)} unit="회" note={`수락률 ${pct(r.acceptRate)}`} />
        <Tile
          label="뜬 티켓의 평균 개선폭"
          value={r.avgGain === null ? '—' : `+${r.avgGain.toFixed(1)}`}
          note="옮기기는 그 칸, 교체는 두 칸 합계"
        />
      </div>
      <div className="grid gap-2.5 sm:grid-cols-2">
        <BucketTable title="종류별" rows={r.byKind} labelOf={(key) => KIND_LABEL[key] ?? key} />
        <BucketTable title="지역별" rows={r.byRegion} labelOf={(key) => regionNameOf(key) || key} />
      </div>
    </Section>
  )
}

function DiagnosisSection({ summary }: { summary: AdminSummary }) {
  const g = summary.diagnosis
  return (
    <Section kicker="COVERAGE" title="진단 커버리지" lead="코스 칸 중 한적도가 매겨진 비율. 예측 없음이 많은 지역은 이름 매칭이 새고 있다는 신호다.">
      <div className={TILES}>
        <Tile label="진단" value={num(g.count)} unit="회" />
        <Tile label="칸" value={num(g.slots)} unit="개" />
        <Tile label="매겨진 비율" value={pct(g.diagnosedRate)} note="예측 대상 칸 중" />
        <Tile label="관광지인데 예측 없음" value={num(g.notForecasted)} unit="칸" />
        <Tile label="날짜가 창 밖" value={num(g.outOfDate)} unit="칸" />
        <Tile label="예측 대상 아님" value={num(g.notTargeted)} unit="칸" note="음식점·숙박·상점" />
      </div>
      <div className={`${CARD} flex flex-col gap-2 p-4`}>
        <p className={CARD_TITLE}>지역별</p>
        {g.byRegion.length === 0 ? (
          <p className="text-hint m-0 text-[12.5px]">아직 진단 기록이 없어요</p>
        ) : (
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {g.byRegion.map((row) => (
              <li key={row.region} className="flex flex-col gap-1">
                <div className="flex items-baseline justify-between gap-3 text-[13px]">
                  <span className="text-fg font-medium">{regionNameOf(row.region) || row.region}</span>
                  <span className="text-muted text-[12px] tabular-nums">
                    {row.count}회 · {row.diagnosed}/{row.slots}칸 · {pct(row.diagnosedRate)}
                  </span>
                </div>
                <Bar share={row.diagnosedRate ?? 0} />
              </li>
            ))}
          </ul>
        )}
      </div>
    </Section>
  )
}

/**
 * 지역 서비스 상태 (2026-09-20, 사용자 결정). 공사 집중률 예측이 비어 있는 지역은 사용자 화면의 지역 목록에서
 * <b>빠진다</b>({@code RegionPicker}) — 그 사실과 이유를 적는 자리가 여기다. 한동안 사용자 화면에 "준비 중"으로
 * 세워 두었는데, 운영 상태는 사용자가 아니라 운영자가 읽을 말이다.
 *
 * <p>값은 앱이 뜰 때 받은 {@code GET /api/regions}의 {@code available}이다 — 서버가 <b>실제 공사 응답</b>으로
 * 정하고, 지역 이름을 박아 둔 곳이 없다. 자료가 돌아오면 이 카드도 사용자 화면도 저절로 바뀐다.
 * 기간 선택과 무관한 "지금" 값이다.
 */
function RegionServiceCard() {
  const all = regionOptions()
  const paused = all.filter((option) => !isOpenRegion(option))
  const open = all.filter(isOpenRegion)
  return (
    <div className={`${CARD} flex flex-col gap-2.5 p-4`}>
      <div className="flex items-baseline justify-between gap-3">
        <p className={CARD_TITLE}>지역 서비스 상태</p>
        <span className="text-muted text-[12px] tabular-nums">
          {all.length}곳 중 {open.length}곳 서비스 중
        </span>
      </div>
      {paused.length === 0 ? (
        <p className="text-hint m-0 text-[12.5px]">모든 지역이 서비스 중이에요</p>
      ) : (
        <>
          <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
            {paused.map((option) => (
              <li key={option.slug} className="flex items-baseline justify-between gap-3 text-[13px]">
                <span className="text-fg font-medium">
                  {option.name} <span className="text-hint font-normal">{option.province}</span>
                </span>
                <span className="bg-moderate-tint text-moderate-deep rounded-chip flex-none px-2 py-0.5 text-[11.5px] font-semibold">
                  일시 중단
                </span>
              </li>
            ))}
          </ul>
          <p className="text-muted m-0 text-[12px] leading-[1.65]">
            한국관광공사 집중률 예측 API가 이 지역의 자료를 제공하지 않고 있어, 지역 선택 목록에서 빼 두었어요.
            자료가 다시 들어오면 자동으로 열립니다. 저장해 둔 코스와 공유 링크는 그대로 열려요.
          </p>
        </>
      )}
      <p className="text-hint m-0 text-[12px] leading-[1.65]">
        서비스 중 · {open.map((option) => option.name).join(' · ')}
      </p>
    </div>
  )
}

function UsageSection({ summary, quota }: { summary: AdminSummary; quota: QuotaSummary | null }) {
  const u = summary.usage
  return (
    <Section kicker="USAGE" title="사용량과 공사 호출" lead="저장과 챗봇은 기간 안 기록, 저장 코스 수는 전체 누적이다. 공사 호출은 오늘치다.">
      <div className={TILES}>
        <Tile label="저장된 코스 (누적)" value={num(u.savedCourses)} unit="개" />
        <Tile label="홈에 나갈 수 있는 코스" value={num(u.publicCourses)} unit="개" note="공개 · 진단됨" />
        <Tile label="챗봇 질문" value={num(u.chatAsked)} unit="회" />
        <Tile
          label="오늘 공사 API 호출"
          value={quota ? num(quota.totalAllApis) : '—'}
          unit="회"
          note={quota ? `가정 한도 ${quota.assumedDailyLimit.toLocaleString()}회 · ${quota.date}` : '집계를 받지 못했어요'}
        />
      </div>
      <StatusList title="챗봇 답의 상태" counts={u.chatStatus} total={u.chatAsked} />
      {quota && (
        <div className={`${CARD} flex flex-col gap-2 p-4`}>
          <p className={CARD_TITLE}>활용신청 단위로 센 호출</p>
          <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
            {quota.apis.map((row) => (
              <li key={row.api} className="flex items-baseline justify-between gap-3 text-[13px]">
                <span className="text-muted">{row.api}</span>
                <span className="text-fg font-mono">
                  {row.total}
                  {row.failure > 0 && <span className="text-crowded-deep"> (실패 {row.failure})</span>}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Section>
  )
}

/* ──────────────────────────────────────────────────────────────
   조각
   ────────────────────────────────────────────────────────────── */

function Section({
  kicker,
  title,
  lead,
  children,
}: {
  kicker: string
  title: string
  lead?: string
  children: React.ReactNode
}) {
  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <p className={KICKER}>{kicker}</p>
        <h2 className={SECTION_TITLE}>{title}</h2>
        {lead && <p className={LEAD}>{lead}</p>}
      </div>
      {children}
    </section>
  )
}

/** 숫자는 고정폭, 한글 값은 아니다 — 한글에 고정폭을 씌우면 자간이 벌어져 낱말이 쪼개진다 */
/**
 * {@code lead}는 맨 위 한눈 요약의 네 칸에만 준다. 아래 절들의 타일과 <b>같은 값</b>을 다시 세운
 * 것이라, 크기가 같으면 어느 쪽이 요약이고 어느 쪽이 내역인지 갈리지 않는다.
 */
function Tile({
  label,
  value,
  unit,
  note,
  lead = false,
}: {
  label: string
  value: string
  unit?: string
  note?: string
  lead?: boolean
}) {
  return (
    <div className={`${CARD} flex flex-col ${lead ? 'gap-1.5 p-4' : 'gap-1 p-3.5'}`}>
      <p className={`m-0 ${lead ? 'text-muted text-[12.5px] font-medium' : 'text-hint text-[11.5px]'}`}>{label}</p>
      <p className="text-fg m-0 flex items-baseline gap-0.5">
        <span
          className={`font-mono leading-none font-semibold tracking-[-0.02em] tabular-nums ${
            lead ? 'text-[28px]' : 'text-[20px]'
          }`}
        >
          {value}
        </span>
        {unit && <span className={`text-muted font-semibold ${lead ? 'text-[13px]' : 'text-[12px]'}`}>{unit}</span>}
      </p>
      {note && <p className="text-hint m-0 text-[11px] leading-[1.5]">{note}</p>}
    </div>
  )
}

/**
 * 첫 응답을 기다리는 동안의 뼈대. 들어올 모양(요약 네 칸 · 추이 카드 · 절 하나)을 미리 깔아 두어
 * 값이 도착했을 때 화면이 튀지 않는다. "불러오는 중…" 한 줄이던 자리다.
 */
function LoadingSkeleton() {
  return (
    <div className="flex flex-col gap-9" role="status" aria-label="통계를 불러오는 중">
      <div className={`${TILES} lg:grid-cols-4`}>
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className={`${CARD} flex flex-col gap-2.5 p-4`}>
            <div className="skeleton h-3 w-16" />
            <div className="skeleton h-7 w-20" />
            <div className="skeleton h-2.5 w-24" />
          </div>
        ))}
      </div>
      <div className="flex flex-col gap-3">
        <div className="skeleton h-4 w-28" />
        <div className={`${CARD} flex flex-col gap-5 p-4`}>
          {[0, 1, 2].map((i) => (
            <div key={i} className="flex flex-col gap-2">
              <div className="skeleton h-3 w-24" />
              <div className="skeleton h-12 w-full" />
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function Bar({ share }: { share: number }) {
  return (
    <div className="bg-line h-1.5 overflow-hidden rounded-full">
      <div className="bg-brand h-full rounded-full" style={{ width: `${Math.round(Math.min(1, share) * 100)}%` }} />
    </div>
  )
}

function RankedList({ title, rows, empty }: { title: string; rows: AdminPlaceCount[]; empty: string }) {
  return (
    <div className={`${CARD} flex flex-col gap-2 p-4`}>
      <p className={CARD_TITLE}>{title}</p>
      {rows.length === 0 ? (
        <p className="text-hint m-0 text-[12.5px]">{empty}</p>
      ) : (
        <ol className="m-0 flex list-none flex-col gap-2 p-0">
          {rows.map((row, index) => (
            <li key={row.placeId} className="flex flex-col gap-1">
              <div className="flex items-baseline gap-2 text-[13px]">
                <span className="text-hint w-5 flex-none font-mono text-[11px]">{index + 1}</span>
                <span className="text-fg min-w-0 flex-1 truncate font-medium">{row.name}</span>
                <span className="text-muted flex-none text-[12px] tabular-nums">
                  {row.count}회 · {pct(row.share)}
                </span>
              </div>
              <div className="pl-7">
                <Bar share={row.share} />
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

function StatusList({ title, counts, total }: { title: string; counts: Record<string, number>; total: number }) {
  const entries = Object.entries(counts).sort((a, b) => b[1] - a[1])
  return (
    <div className={`${CARD} flex flex-col gap-2 p-4`}>
      <p className={CARD_TITLE}>{title}</p>
      {entries.length === 0 ? (
        <p className="text-hint m-0 text-[12.5px]">아직 기록이 없어요</p>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
          {entries.map(([status, count]) => (
            <li key={status} className="flex items-baseline justify-between gap-3 text-[13px]">
              {/*
                읽는 말만 세운다. 옆에 서버 enum(RECOMMENDED …)을 고정폭으로 같이 적었더니 줄마다
                같은 말을 두 번 하고, 좁은 화면에서는 그 코드가 줄을 넘겼다. 코드는 title로 남긴다 —
                모르는 값(라벨 없음)만 코드 그대로 선다.
              */}
              <span className="text-muted min-w-0" title={status}>
                {STATUS_LABEL[status] ?? <span className="font-mono text-[12px]">{status}</span>}
              </span>
              <span className="text-fg flex-none font-mono tabular-nums">
                {count} <span className="text-hint text-[11.5px]">({pct(total > 0 ? count / total : null)})</span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function BucketTable({
  title,
  rows,
  labelOf,
}: {
  title: string
  rows: AdminBucket[]
  labelOf: (key: string) => string
}) {
  return (
    <div className={`${CARD} flex flex-col gap-2 p-4`}>
      {/* "4/18"만 서 있으면 무엇 나누기 무엇인지 알 수 없다. 제목 줄 오른쪽에 한 번만 적는다 */}
      <div className="flex items-baseline justify-between gap-3">
        <p className={CARD_TITLE}>{title}</p>
        {rows.length > 0 && <span className="text-hint text-[11px]">고름 / 뜸</span>}
      </div>
      {rows.length === 0 ? (
        <p className="text-hint m-0 text-[12.5px]">아직 기록이 없어요</p>
      ) : (
        <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
          {rows.map((row) => (
            <li key={row.key} className="flex items-baseline justify-between gap-3 text-[13px]">
              <span className="text-muted min-w-0">{labelOf(row.key)}</span>
              <span className="text-fg flex-none font-mono tabular-nums">
                {row.accepted}/{row.shown} <span className="text-hint text-[11.5px]">({pct(row.rate)})</span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function num(value: number): string {
  return value.toLocaleString()
}

/** 유효 장소 수. 소수 한 자리 — 3.0곳과 3.4곳은 다른 이야기다 */
function places(value: number | null): string {
  return value === null ? '—' : value.toFixed(1)
}

/** yyyy-MM-dd → M/D */
function shortDate(iso: string): string {
  const [, month, day] = iso.split('-')
  return `${Number(month)}/${Number(day)}`
}

/** 0~1 비율을 %로. 분모가 0이면 서버가 null을 주고, 그때는 줄표다 — 0%와 "잴 수 없음"은 다른 말이다 */
function pct(value: number | null): string {
  return value === null ? '—' : `${Math.round(value * 100)}%`
}
