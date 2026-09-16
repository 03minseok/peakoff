import { useEffect, useMemo, useState } from 'react'
import { ApiRequestError, diagnoseCourse } from '../services/api'
import type { CourseDiagnosis, CourseSlotRequest } from '../types/api'
import type { TripPlan } from '../state/tripTypes'

/** days[일차][순서] 구조를 서버가 받는 평평한 슬롯 목록으로 편다. */
export function toSlots(days: string[][]): CourseSlotRequest[] {
  return days.flatMap((placeIds, dayIndex) =>
    placeIds.map((placeId, orderIndex) => ({
      day: dayIndex + 1,
      order: orderIndex + 1,
      placeId,
    })),
  )
}

/**
 * 두 진단에서 <b>모두 점수가 매겨진 자리</b>만 남긴 코스(원안의 장소로). 견줄 수 없으면 null.
 *
 * <h3>왜 필요한가</h3>
 * 코스 총점은 <b>진단된 칸의 평균</b>이라, 예상 혼잡 자료가 없는 곳으로 바꾸면 그 칸이 분모에서 빠진다.
 * 사람이 바꾸는 자리는 대개 가장 붐비는 칸이라 제일 낮은 점수가 평균에서 사라지며 총점이 저절로 오른다 —
 * 코스가 한적해진 것이 아니라 못 매긴 칸이 하나 는 것이다(실측: 99.6%가 오르고 중앙값 +4,
 * {@code analysis/concentration-curve/}).
 *
 * <p>이 목록으로 원안을 한 번 더 진단하면 <b>분모가 같은 값</b>이 나와, 날짜 이동처럼 실제로 잰 개선만
 * 따로 떼어 볼 수 있다. 평균은 여전히 서버가 낸다 — 화면은 어느 자리를 맞댈지만 고른다.
 *
 * <h3>언제 null인가</h3>
 * 분모가 애초에 같거나(견줄 필요가 없다), 남는 자리가 둘 미만이거나,
 * <b>개선안에서 점수가 매겨진 자리가 원안에서는 비어 있을 때</b>다. 마지막 경우를 빼는 이유는
 * 그때 개선안 총점이 곧 공통 자리의 평균이 아니게 되어, 한 번 더 부르는 것으로 끝나지 않기 때문이다.
 */
export function commonScoredDays(
  before: CourseDiagnosis | null,
  after: CourseDiagnosis | null,
): string[][] | null {
  if (before === null || after === null || before.diagnosedCount === after.diagnosedCount) {
    return null
  }
  const key = (slot: { day: number; order: number }) => `${slot.day}:${slot.order}`
  const beforeScored = new Set(before.slots.filter((slot) => slot.quietness !== null).map(key))
  const afterScored = after.slots.filter((slot) => slot.quietness !== null)
  if (afterScored.length < 2 || !afterScored.every((slot) => beforeScored.has(key(slot)))) {
    return null
  }
  const keep = new Set(afterScored.map(key))
  const days: string[][] = Array.from({ length: before.days }, () => [])
  for (const slot of before.slots) {
    if (keep.has(key(slot))) {
      days[slot.day - 1]?.push(slot.place.id)
    }
  }
  return days
}

export type DiagnosisState =
  /** 진단할 코스가 없다 (조건 미입력, 원안 미확정 등) */
  | { phase: 'idle' }
  /** 첫 진단. 보여줄 이전 결과가 아직 없다 */
  | { phase: 'loading' }
  /**
   * 다시 진단 중인데 <b>이전 결과를 들고 있다.</b>
   *
   * <p>이 상태가 없으면 장소를 교체할 때마다 화면이 통째로 사라진다.
   * 이 앱의 핵심 루프가 "붐비는 곳 → 교체 → 총점이 오르는 걸 확인"인데,
   * 교체하는 순간 비교 대상이던 총점이 눈앞에서 없어지면 확인할 것이 남지 않는다.
   * 스크롤도 맨 위로 튀고, 지도는 새 인스턴스로 다시 그려진다.
   */
  | { phase: 'refreshing'; diagnosis: CourseDiagnosis }
  | { phase: 'loaded'; diagnosis: CourseDiagnosis }
  | { phase: 'error'; message: string }

/**
 * 지금 화면에 그릴 수 있는 진단 결과. 없으면 null.
 *
 * <p>{@code loaded}와 {@code refreshing}을 같게 다룬다 — 다시 계산하는 동안에도
 * 직전 결과는 여전히 유효한 화면이다.
 */
export function currentDiagnosis(state: DiagnosisState): CourseDiagnosis | null {
  return state.phase === 'loaded' || state.phase === 'refreshing' ? state.diagnosis : null
}

/**
 * 코스 하나를 진단한다.
 *
 * 훅으로 뺀 이유: 최종 비교 화면이 <b>원안과 개선안을 각각</b> 진단해야 한다.
 * 같은 호출 로직을 두 벌 쓰면 한쪽만 고치는 사고가 난다.
 *
 * days가 바뀌면 자동으로 다시 진단한다. 대안을 교체했을 때 별도 버튼 없이
 * 결과가 갱신되는 것이 이 덕분이다.
 */
export function useDiagnosis(plan: TripPlan | null, days: string[][] | null): DiagnosisState {
  const [state, setState] = useState<DiagnosisState>({ phase: 'idle' })

  const slots = useMemo(() => (days ? toSlots(days) : []), [days])

  useEffect(() => {
    if (!plan || slots.length === 0) {
      setState({ phase: 'idle' })
      return
    }

    const controller = new AbortController()
    /*
     * 이미 결과가 있으면 그것을 든 채 refreshing으로 넘어간다.
     * 여기서 loading으로 덮으면 화면이 비므로, 첫 진단일 때만 loading이다.
     */
    setState((previous) =>
      previous.phase === 'loaded' || previous.phase === 'refreshing'
        ? { phase: 'refreshing', diagnosis: previous.diagnosis }
        : { phase: 'loading' },
    )

    diagnoseCourse(
      { region: plan.region, startDate: plan.startDate, nights: plan.nights, slots },
      controller.signal,
    )
      .then((diagnosis) => setState({ phase: 'loaded', diagnosis }))
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === 'AbortError') {
          return
        }
        setState({
          phase: 'error',
          message: error instanceof ApiRequestError ? error.message : '진단하지 못했습니다.',
        })
      })

    return () => controller.abort()
  }, [plan, slots])

  return state
}
