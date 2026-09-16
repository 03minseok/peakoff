/**
 * 그려서 쓰는 아이콘.
 *
 * <p><b>유니코드 글자를 아이콘 자리에 쓰지 않는다.</b> `×`나 `›` 같은 글자는 글꼴에 따라
 * 굵기·크기·세로 위치가 제각각이라, 버튼 한가운데 놓아도 광학적으로 맞지 않고
 * 기기마다 다르게 보인다. 획을 직접 그리면 굵기와 크기를 한 곳에서 정할 수 있다.
 *
 * <p>규격은 {@link ./Nav}가 쓰는 것과 같다 — 20×20 좌표계, 획 1.6, 둥근 끝.
 * 색은 {@code currentColor}라 감싼 글자의 색을 그대로 따라간다.
 * (Nav는 이 파일보다 먼저 자기 것을 들고 있다. 화면 이동이 걸린 곳이라 그대로 뒀다.)
 *
 * <p>여기엔 <b>지금 쓰이는 것만</b> 둔다. 언젠가 쓸 것 같은 아이콘을 미리 채워두면
 * 어느 것이 살아 있는지 알 수 없어진다.
 */

/** 모든 아이콘이 공유하는 획 규격. 여기만 고치면 전부 함께 바뀐다. */
const ICON = {
  viewBox: '0 0 20 20',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.6,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
  'aria-hidden': true,
}

interface Props {
  /** 기본값은 쓰임마다 다르다. 닫기는 작게, 장식은 크게 */
  size?: number
  className?: string
}

/** 닫기. 누르는 자리(28px)보다 표시를 작게 두어 조용히 남는다 */
export function Close({ size = 14, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <path d="M5.5 5.5 14.5 14.5M14.5 5.5 5.5 14.5" />
    </svg>
  )
}

/**
 * 하트. 찜한 곳에 <b>색이 찬다.</b>
 *
 * <p>⚠️ <b>이 아이콘만 좌표계가 24×24다.</b> 다른 것들은 획 몇 개라 20×20에 그렸지만
 * 하트는 곡선이 이어진 하나의 형태라, 널리 쓰이는 24 기준 경로를 그대로 옮기는 편이
 * 손으로 다시 그리는 것보다 정확하다. 획 굵기도 같은 비율(1.6 × 24/20)로 키워야
 * 다른 아이콘 옆에서 같은 두께로 보인다.
 *
 * <p><b>켜고 끄는 것은 채움뿐</b>이다. 크기·위치·획이 그대로라 눌러도 자리가 흔들리지 않는다 —
 * 아이콘을 통째로 갈아끼우면 두 그림의 여백이 달라 하트가 튄다.
 */
export function Heart({ size = 20, className = '', filled = false }: Props & { filled?: boolean }) {
  return (
    <svg
      {...ICON}
      viewBox="0 0 24 24"
      strokeWidth={1.9}
      fill={filled ? 'currentColor' : 'none'}
      width={size}
      height={size}
      className={className}
    >
      <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z" />
    </svg>
  )
}

/** 오른쪽 꺾쇠. "누르면 이어진다"는 뜻으로만 쓴다 */
export function ChevronRight({ size = 16, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <path d="M8 5.5 12.5 10 8 14.5" />
    </svg>
  )
}

/**
 * 아래 꺾쇠. <b>펼쳐지는 것</b>에만 붙인다 — 오른쪽 꺾쇠(이어서 간다)와 뜻이 갈린다.
 *
 * <p>열렸을 때 180도 돌려 쓴다. 위·아래 두 그림을 갈아끼우면 두 경로의 여백이 달라
 * 꺾쇠가 미세하게 튄다.
 */
export function ChevronDown({ size = 16, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <path d="M5.5 8 10 12.5 14.5 8" />
    </svg>
  )
}

/**
 * 달력. 날짜를 고르는 칸 앞에 선다.
 *
 * <p>고리 두 개를 위로 세워 그린다. 상자만 그리면 창문·카드와 구별되지 않는다 —
 * 달력을 달력으로 읽히게 하는 것은 이 두 획이다.
 */
export function Calendar({ size = 18, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <rect x="3" y="4.5" width="14" height="12.5" rx="2.5" />
      <path d="M3 8.5h14M7 2.8v3.2M13 2.8v3.2" />
    </svg>
  )
}

/** 왼쪽 꺾쇠. 되돌아가는 링크 앞에 붙는다 */
export function ChevronLeft({ size = 16, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <path d="M12 5.5 7.5 10 12 14.5" />
    </svg>
  )
}

/** 위로 옮기기 */
export function ArrowUp({ size = 16, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <path d="M10 15.5V4.5M5.5 9 10 4.5 14.5 9" />
    </svg>
  )
}

/** 아래로 옮기기 */
export function ArrowDown({ size = 16, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <path d="M10 4.5v11M14.5 11 10 15.5 5.5 11" />
    </svg>
  )
}

/**
 * 오른쪽 화살표. 최종 비교 화면에서 <b>원안 → 개선안</b>을 잇는다.
 *
 * <p>꺾쇠가 아니라 화살표인 이유: 꺾쇠는 "이어서 간다"는 이동 신호이고,
 * 이 자리는 "이것이 저것으로 바뀌었다"는 변환을 말한다. 뜻이 다르면 모양도 달라야 한다.
 */
export function ArrowRight({ size = 16, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <path d="M4.5 10h11M11 5.5 15.5 10 11 14.5" />
    </svg>
  )
}

/**
 * 담아 넣기. 저장 시트와 빈 상태의 아이콘 자리에 쓴다.
 *
 * <p>선 위로 화살표가 내려오는 모양이라 "여기에 담긴다"가 읽힌다.
 * 그냥 아래 화살표(↓)는 스크롤이나 정렬로도 읽혀 뜻이 흐려진다.
 */
export function ArrowDownToLine({ size = 20, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <path d="M10 3.5v8M6.5 8.5 10 12l3.5-3.5M4.5 16h11" />
    </svg>
  )
}

/**
 * 사슬 고리 — "링크".
 *
 * <p>⚠️ 이름에 {@code Icon}이 붙은 유일한 아이콘이다. 여러 화면이 react-router의 {@code Link}를
 * 쓰고 있어, 같은 이름이면 한 파일에서 둘을 함께 부를 수 없다. 이름이 부딪히는 자리를
 * 만들지 않으려고 여기서만 접미사를 단다.
 *
 * <p>고리 둘을 <b>각각 한 획</b>으로 그린다 — 가운데가 겹쳐 보이도록 반대편으로 조금씩
 * 넘어가게 두면, 두 도형을 따로 그리지 않아도 이어진 사슬로 읽힌다.
 */
export function LinkIcon({ size = 18, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <path d="M8.33 10.83a4.17 4.17 0 0 0 6.29.45l2.5-2.5a4.17 4.17 0 0 0-5.89-5.89l-1.44 1.43" />
      <path d="M11.67 9.17a4.17 4.17 0 0 0-6.29-.45l-2.5 2.5a4.17 4.17 0 0 0 5.89 5.89l1.43-1.43" />
    </svg>
  )
}

/**
 * 알림. 동그라미 안의 느낌표.
 *
 * <p>느낌표를 <b>획 두 개로</b> 그린다 — 세로 막대와 아래 점. 점을 아주 짧은 선으로 두면
 * {@code strokeLinecap: round} 덕에 동그란 점이 되어, 원 하나를 따로 그리는 것보다
 * 다른 아이콘과 굵기가 정확히 같아진다.
 */
export function Alert({ size = 15, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <circle cx="10" cy="10" r="7" />
      <path d="M10 6.6v4" />
      <path d="M10 13.4v0" />
    </svg>
  )
}

/**
 * 코스 — <b>점 둘을 잇는 길</b>.
 *
 * <p>지도 핀이 아니라 <b>경로</b>를 그린다. 이 서비스에서 코스는 장소 하나가 아니라
 * 순서대로 이은 여러 곳이고, 핀 하나는 "장소"를 뜻해 찜과 갈리지 않는다.
 * 위와 아래 점, 그 사이를 굽어 잇는 선 — 여행 카드의 날짜 축이 쓰는 그림과 같은 뜻이다.
 */
export function Route({ size = 20, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <circle cx="5.5" cy="5" r="2.1" />
      <circle cx="14.5" cy="15" r="2.1" />
      <path d="M7.6 5h4.15a2.6 2.6 0 0 1 0 5.2H8.25a2.6 2.6 0 0 0 0 5.2h4.15" />
    </svg>
  )
}

/**
 * 지도 — <b>세 폭으로 접힌 종이 지도</b>.
 *
 * <p>{@link Route}(길)와 뜻이 다르다. 저쪽은 "순서대로 이은 여러 곳"이고, 이것은
 * <b>그것을 펼쳐 보는 물건</b>이다. 저장된 여행 시트의 "코스 동선 보기"가 쓴다 —
 * 누르면 열리는 것이 경로가 아니라 지도라서, 문패에는 지도가 선다.
 *
 * <p>접힌 자리 두 줄이 폭을 셋으로 가른다. 가르는 선이 없으면 그냥 사각형이라
 * 이 크기에서는 사진 액자와 구분되지 않는다.
 */
export function MapIcon({ size = 20, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <path d="M2.5 5.2 7.5 3.2 12.5 5.2 17.5 3.2v11.6l-5 2-5-2-5 2z" />
      <path d="M7.5 3.2v11.6M12.5 5.2v11.6" />
    </svg>
  )
}

/**
 * 여행 — <b>손잡이 달린 가방</b>.
 *
 * <p>코스 여럿을 하나로 묶은 것이 여행이다. 가방은 "담는 그릇"을 곧바로 말하고,
 * 위의 {@link Route}(길)와 생김새가 겹치지 않는다 — 둘이 이 화면에서 나란히 선다.
 */
export function Bag({ size = 20, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <rect x="2.6" y="6.4" width="14.8" height="10" rx="2.4" />
      <path d="M7.2 6.4V5.1a1.7 1.7 0 0 1 1.7-1.7h2.2a1.7 1.7 0 0 1 1.7 1.7v1.3" />
    </svg>
  )
}

/*
 * ■ 아래 셋은 <b>채운 그림</b>이다 — 이 파일의 획 규격에서 벗어나는 유일한 묶음 (2026-09-16)
 *
 * 결과 화면 요약 상자에서 <b>색 원 안의 문패</b>로 선다. 옅은 색 바탕 위에 1.6 획을 그리니
 * 선이 바탕에 녹아 흐리게 보였다 — 문패는 한눈에 무엇인지 알려야 하는 자리라 면으로 채운다.
 * 줄기처럼 가는 부분만 획을 남긴다. 색은 여전히 {@code currentColor}다.
 */
const SOLID = { fill: 'currentColor', stroke: 'none' } as const

/**
 * 새싹 — <b>한적도</b>의 문패.
 *
 * <p>한적함을 "비어 있음"으로 그리면 손실로 읽힌다. 이 서비스가 말하려는 것은 <b>여유</b>이고,
 * 자라는 것은 비어 있는 것과 뜻이 다르다 — 화면 문구("발견")와 같은 방향을 고른다.
 */
export function Sprout({ size = 20, className = '' }: Props) {
  return (
    <svg {...ICON} strokeWidth={2} width={size} height={size} className={className}>
      <path d="M10 17.6v-6.8" />
      <path {...SOLID} d="M9.3 11.4C9.3 7.9 6.5 5.1 3 5.1c0 3.5 2.8 6.3 6.3 6.3Z" />
      <path {...SOLID} d="M10.7 11.4c0-4 3.3-7.3 7.3-7.3 0 4-3.3 7.3-7.3 7.3Z" />
    </svg>
  )
}

/**
 * 지도 핀 — <b>교체한 곳</b>의 문패.
 *
 * <p>{@link MapIcon}(펼쳐 보는 지도)·{@link Route}(순서대로 이은 길)와 뜻이 다르다.
 * 이것은 <b>자리 하나</b>다 — 바꾼 것이 코스 전체가 아니라 칸 하나씩이라는 사실을 그린다.
 * 가운데 구멍은 짝수 규칙({@code evenodd})으로 뚫는다 — 바탕색을 칠해 흉내 내면 원 색이 바뀔 때 어긋난다.
 */
export function Pin({ size = 20, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <path
        {...SOLID}
        fillRule="evenodd"
        d="M10 18s6-5.3 6-9.6a6 6 0 1 0-12 0C4 12.7 10 18 10 18Zm0-7.3a2.3 2.3 0 1 0 0-4.6 2.3 2.3 0 0 0 0 4.6Z"
      />
    </svg>
  )
}

/**
 * 사람 둘 — <b>붐비는 곳</b>의 문패.
 *
 * <p>⚠️ 사람을 <b>세지 않는다.</b> 집중률은 인원이 아니라 그 장소의 최대 피크 대비 상대값이라
 * (CLAUDE.md 9.4-2), 이 그림은 "몇 명"이 아니라 <b>어떤 종류의 칸인가</b>를 가리키는 문패다.
 * {@link User}(계정) 하나와 갈리도록 둘을 겹쳐 그리고, 뒤 사람은 옅게 둔다.
 */
export function People({ size = 20, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <g opacity={0.7}>
        <circle {...SOLID} cx="13.8" cy="6.6" r="2.4" />
        <path {...SOLID} d="M13.9 10.9c2.4 0 4 1.9 4 4.6v.5h-3.7c0-2.1-.7-3.9-2-5 .5-.1 1.1-.1 1.7-.1Z" />
      </g>
      <circle {...SOLID} cx="7.4" cy="6.9" r="2.9" />
      <path {...SOLID} d="M2.2 16.4c0-3.1 2.2-5.2 5.2-5.2s5.2 2.1 5.2 5.2v.6H2.2Z" />
    </svg>
  )
}

/** 계정 — 어깨와 머리. 프로필 그림({@code ProfileAvatar})과 같은 형태를 획으로만 그린다 */
export function User({ size = 20, className = '' }: Props) {
  return (
    <svg {...ICON} width={size} height={size} className={className}>
      <circle cx="10" cy="6.6" r="3.1" />
      <path d="M3.9 16.6a6.1 6.1 0 0 1 12.2 0" />
    </svg>
  )
}
