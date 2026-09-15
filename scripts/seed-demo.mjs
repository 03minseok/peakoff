/**
 * 시연용 데이터를 실제 API로 넣는다 — 계정 · 저장 코스 · 여행 묶음 · 찜.
 *
 * DB에 직접 쓰지 않는다. 비밀번호 해시·장소 이름 스냅샷·공유 토큰을 서버가 채우게 두고,
 * 코스 점수는 진단 API(/api/courses/diagnose)로 실제 값을 받아 저장한다 — 그래야 홈의
 * "다른 사람들의 여행"에 진짜 점수로 뜬다. 공사 API 호출 이력도 그 과정에서 실제로 남는다.
 *
 * 실행:
 *   SEED_PASSWORD=원하는비밀번호 node scripts/seed-demo.mjs
 *   BASE_URL=https://서버주소 SEED_PASSWORD=… node scripts/seed-demo.mjs   # 배포 서버
 *
 * 환경변수:
 *   BASE_URL       기본 http://localhost:8080
 *   SEED_PASSWORD  필수. 모든 시연 계정이 같은 비밀번호를 쓴다 (8자 이상)
 *   SEED_ACCOUNTS  기본 10
 *
 * 다시 돌리면 같은 계정으로 로그인해서 그 계정의 코스·여행·찜을 지우고 새로 넣는다.
 * 의존성 없음 — Node 18+의 내장 fetch만 쓴다.
 */

const BASE_URL = (process.env.BASE_URL ?? 'http://localhost:8080').replace(/\/$/, '')
const PASSWORD = process.env.SEED_PASSWORD
const ACCOUNTS = Number(process.env.SEED_ACCOUNTS ?? 10)

if (!PASSWORD || PASSWORD.length < 8) {
  console.error('SEED_PASSWORD 환경변수가 필요합니다 (8자 이상).')
  process.exit(1)
}

/** 닉네임은 12자 이하(Member.NICKNAME_MAX_LENGTH). 홈 카드에 그대로 보인다 */
const NICKNAMES = [
  '여행하는 민지', '느긋한 도윤', '주말탐험가', '바다보러가자', '역사덕후 서준',
  '한적한길', '뚜벅이 지우', '카페투어 하은', '산책하는 준서', '새벽출발',
  '골목여행자', '사진찍는 수아',
]

/** 코스 이름 재료. 지역 이름 뒤에 붙인다 (30자 이하) */
const COURSE_THEMES = ['느긋한 하루', '역사 산책', '바다와 노을', '골목 탐방', '가족 나들이', '혼자 떠나는', '주말 소풍', '천천히 걷기']
const TRIP_THEMES = ['가을 여행', '주말 나들이', '올해의 여행', '다음 휴가', '부모님과']

// ─── HTTP ────────────────────────────────────────────────────────────────

async function api(method, path, { token, body } = {}) {
  const response = await fetch(`${BASE_URL}/api${path}`, {
    method,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const text = await response.text()
  const json = text ? JSON.parse(text) : {}
  if (!response.ok || json.success === false) {
    const error = new Error(`${method} ${path} → ${response.status} ${json.error?.message ?? text.slice(0, 200)}`)
    error.status = response.status
    throw error
  }
  return json.data
}

// ─── 무작위 ──────────────────────────────────────────────────────────────

const randomInt = (min, max) => min + Math.floor(Math.random() * (max - min + 1))
const pick = (items) => items[randomInt(0, items.length - 1)]
function sample(items, count) {
  const pool = [...items]
  const out = []
  while (out.length < count && pool.length > 0) {
    out.push(pool.splice(randomInt(0, pool.length - 1), 1)[0])
  }
  return out
}

const addDays = (isoDate, days) => {
  const date = new Date(`${isoDate}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}
const daysBetween = (from, to) => Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000)

// ─── 서버 상태 ────────────────────────────────────────────────────────────

/** 코스에 담을 만한 곳만. 서버 PlaceCategories.isCourseCandidate와 CoursePage의 칩 필터를 따른다 */
const isCourseCandidate = (place) =>
  !['FD', 'AC', 'EV'].includes(place.categoryCode) && !/리조트|콘도/.test(place.name)

async function loadCatalog() {
  const regions = (await api('GET', '/regions')).filter((region) => region.available)
  if (regions.length === 0) throw new Error('열린 지역이 없습니다.')

  const window = await api('GET', '/dates/forecast-window')
  // 예측 창 안의 날짜여야 점수가 나온다. 창 끝을 모르면 일주일 안으로 잡는다.
  const lastDate = window.lastDate ?? addDays(window.firstDate, 7)

  const placesByRegion = new Map()
  for (const region of regions) {
    const places = (await api('GET', `/places?region=${region.slug}&limit=100`)).filter(isCourseCandidate)
    if (places.length >= 4) placesByRegion.set(region.slug, places)
  }
  return { regions: regions.filter((r) => placesByRegion.has(r.slug)), placesByRegion, firstDate: window.firstDate, lastDate }
}

// ─── 계정 하나 ────────────────────────────────────────────────────────────

async function signupOrLogin(email, nickname) {
  try {
    const auth = await api('POST', '/auth/signup', {
      body: { email, password: PASSWORD, passwordConfirm: PASSWORD, nickname, termsAgreed: true },
    })
    return { token: auth.token, created: true }
  } catch (error) {
    if (error.status !== 409) throw error
    const auth = await api('POST', '/auth/login', { body: { email, password: PASSWORD } })
    return { token: auth.token, created: false }
  }
}

/** 다시 돌려도 쌓이지 않게 그 계정의 것을 전부 지운다 */
async function clearAccount(token) {
  for (const trip of await api('GET', '/trips', { token })) await api('DELETE', `/trips/${trip.id}`, { token })
  for (const course of await api('GET', '/courses', { token })) await api('DELETE', `/courses/${course.id}`, { token })
  for (const favorite of await api('GET', '/favorites', { token })) {
    await api('DELETE', `/favorites/${encodeURIComponent(favorite.placeId)}`, { token })
  }
}

/** 한적 등급의 하한. 서버 CongestionLevel.QUIET_THRESHOLD와 같다 */
const QUIET_THRESHOLD = 65

/**
 * 시연 코스 중 한적 코스의 몫 (2026-09-16).
 *
 * 무작위로 담으면 평균이 거의 늘 "보통"이라 홈의 "다른 사람들의 여행"이 한 가지 색이었다.
 * 이 몫만큼은 <b>그 방문일에 실제로 한적 예측인 곳</b>(/api/places/quiet)으로 담고, 진단 점수가
 * 한적이 나올 때까지 날짜를 바꿔 다시 짠다. 점수를 지어내지 않는다 — 전부 진단 API가 준 값이다.
 */
const QUIET_COURSE_SHARE = 0.6
const QUIET_ATTEMPTS = 5

function randomStart(catalog, nights) {
  // 시작일: 창 안에서 여행 마지막 날까지 들어가게. 오늘 당일은 피한다.
  const latestStart = addDays(catalog.lastDate, -nights)
  const span = Math.max(0, daysBetween(catalog.firstDate, latestStart) - 1)
  return addDays(catalog.firstDate, 1 + randomInt(0, span))
}

function randomSlots(places, nights) {
  const slots = []
  const used = new Set()
  for (let day = 1; day <= nights + 1; day++) {
    const chosen = sample(places.filter((p) => !used.has(p.id)), randomInt(3, 5))
    chosen.forEach((place, index) => {
      used.add(place.id)
      slots.push({ day, order: index + 1, placeId: place.id })
    })
  }
  return slots
}

/** 날마다 그날 한적 예측인 곳에서 3~4곳. 모자라면 그날은 있는 만큼만 담는다 */
async function quietSlots(region, startDate, nights) {
  const slots = []
  const used = new Set()
  for (let day = 1; day <= nights + 1; day++) {
    const date = addDays(startDate, day - 1)
    const spots = (await api('GET', `/places/quiet?region=${region.slug}&date=${date}&limit=6`))
      .map((spot) => spot.place)
      .filter((place) => isCourseCandidate(place) && !used.has(place.id))
    sample(spots, randomInt(3, 4)).forEach((place, index) => {
      used.add(place.id)
      slots.push({ day, order: index + 1, placeId: place.id })
    })
  }
  return slots
}

async function buildCourse(token, catalog, region, wantQuiet) {
  const places = catalog.placesByRegion.get(region.slug)
  let nights, startDate, slots, diagnosis
  for (let attempt = 1; attempt <= (wantQuiet ? QUIET_ATTEMPTS : 1); attempt++) {
    nights = wantQuiet ? randomInt(0, 1) : randomInt(0, 2)
    startDate = randomStart(catalog, nights)
    slots = wantQuiet ? await quietSlots(region, startDate, nights) : randomSlots(places, nights)
    if (slots.length < 2) slots = randomSlots(places, nights)
    diagnosis = await api('POST', '/courses/diagnose', { body: { region: region.slug, startDate, nights, slots } })
    if (!wantQuiet || (diagnosis.totalQuietness ?? 0) >= QUIET_THRESHOLD) break
  }
  const name = `${region.name} ${pick(COURSE_THEMES)}`.slice(0, 30)
  return api('POST', '/courses', {
    token,
    body: {
      name,
      region: region.slug,
      startDate,
      nights,
      totalQuietness: diagnosis.totalQuietness,
      diagnosedCount: diagnosis.diagnosedCount,
      forecastTargetCount: diagnosis.forecastTargetCount,
      isPublic: Math.random() < 0.7,
      slots,
    },
  })
}

async function prepareAccount(index, catalog) {
  const email = `demo${String(index).padStart(2, '0')}@peakoff.test`
  const nickname = NICKNAMES[(index - 1) % NICKNAMES.length]
  const { token, created } = await signupOrLogin(email, nickname)
  await clearAccount(token)
  return {
    email,
    nickname,
    token,
    created,
    // 한 계정이 한두 지역에 몰리게 — 실제 사용자처럼
    homeRegions: sample(catalog.regions, randomInt(1, 2)),
    courseTarget: randomInt(2, 4),
    courses: [],
  }
}

async function finishAccount(account, catalog) {
  const { token, homeRegions, courses } = account
  const trips = []
  for (let i = 0; i < randomInt(1, 2); i++) {
    const trip = await api('POST', '/trips', { token, body: { name: `${pick(homeRegions).name} ${pick(TRIP_THEMES)}`.slice(0, 30) } })
    for (const course of sample(courses, randomInt(1, courses.length))) {
      await api('POST', `/trips/${trip.id}/courses`, { token, body: { courseId: course.id } })
    }
    trips.push(trip)
  }

  const favoritePool = homeRegions.flatMap((region) => catalog.placesByRegion.get(region.slug))
  const favorites = sample(favoritePool, randomInt(3, 5))
  for (const place of favorites) await api('PUT', `/favorites/${encodeURIComponent(place.id)}`, { token })

  const scored = courses.filter((c) => c.totalQuietness !== null).length
  console.log(
    `${account.created ? '가입' : '로그인'} ${account.email} (${account.nickname}) — 코스 ${courses.length}개(점수 ${scored}개) · 여행 ${trips.length}개 · 찜 ${favorites.length}곳 · ${homeRegions.map((r) => r.name).join('/')}`,
  )
}

// ─── main ────────────────────────────────────────────────────────────────

const catalog = await loadCatalog()
console.log(`${BASE_URL} — 지역 ${catalog.regions.length}곳, 예측 창 ${catalog.firstDate} ~ ${catalog.lastDate}`)

const accounts = []
for (let i = 1; i <= ACCOUNTS; i++) {
  try {
    accounts.push(await prepareAccount(i, catalog))
  } catch (error) {
    console.error(`demo${String(i).padStart(2, '0')} 준비 실패: ${error.message}`)
  }
}

/*
 * 코스는 계정을 돌아가며 한 개씩 저장한다.
 *
 * 홈의 "다른 사람들의 여행"은 <b>최근 저장된 12개</b>에서 공개 코스를 고른다. 계정 순서대로
 * 몰아 넣으면 마지막 한두 계정의 코스만 그 12개에 들어가 홈에 두 사람만 보인다 —
 * 실제로 그랬다(2026-09-16). 돌아가며 넣으면 마지막 12개가 열 사람 것이 된다.
 */
const rounds = Math.max(0, ...accounts.map((a) => a.courseTarget))
let courseIndex = 0
for (let round = 0; round < rounds; round++) {
  for (const account of accounts) {
    if (account.courses.length >= account.courseTarget) continue
    // 다섯 개 중 셋이 한적 코스 — 저장 순서 전체에 고르게 섞여 홈의 최근 12개에도 반 넘게 든다
    const wantQuiet = (courseIndex++ % 5) < Math.round(QUIET_COURSE_SHARE * 5)
    try {
      account.courses.push(await buildCourse(account.token, catalog, pick(account.homeRegions), wantQuiet))
    } catch (error) {
      console.error(`${account.email} 코스 저장 실패: ${error.message}`)
    }
  }
}

let failed = ACCOUNTS - accounts.length
for (const account of accounts) {
  try {
    await finishAccount(account, catalog)
  } catch (error) {
    failed++
    console.error(`${account.email} 실패: ${error.message}`)
  }
}
const allCourses = accounts.flatMap((a) => a.courses)
const quietCourses = allCourses.filter((c) => (c.totalQuietness ?? 0) >= QUIET_THRESHOLD).length
console.log(`\n코스 ${allCourses.length}개 중 한적(${QUIET_THRESHOLD}+) ${quietCourses}개`)
console.log(failed === 0 ? `\n완료. 비밀번호는 전부 SEED_PASSWORD 값입니다.` : `\n${failed}개 계정 실패.`)
process.exit(failed === 0 ? 0 : 1)
