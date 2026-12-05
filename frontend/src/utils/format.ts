export function formatKrw(value: number): string {
  const sign = value < 0 ? "-" : "";
  const abs = Math.abs(Math.round(value));
  return `${sign}₩${abs.toLocaleString("ko-KR")}`;
}

export function formatKrwCompact(value: number): string {
  const sign = value < 0 ? "-" : "";
  const abs = Math.abs(value);
  if (abs >= 100_000_000) {
    return `${sign}${(abs / 100_000_000).toFixed(1)}억`;
  }
  if (abs >= 10_000) {
    return `${sign}${Math.round(abs / 10_000).toLocaleString("ko-KR")}만`;
  }
  return `${sign}${Math.round(abs).toLocaleString("ko-KR")}원`;
}

export function formatNumber(value: number): string {
  return Math.round(value).toLocaleString("ko-KR");
}

export function formatPct(value: number): string {
  return `${value.toFixed(1)}%`;
}

export function formatTimestampKst(iso?: string | null): string {
  if (!iso) return "미기록";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(d);
}

export function todayIso(): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
  return parts;
}

export const CHANNEL_LABELS: Record<string, string> = {
  travelpayouts: "Travelpayouts",
  coupang: "쿠팡 파트너스",
  adsense: "Google AdSense",
  insurance: "여행자보험",
  esim: "eSIM",
  hotel: "숙소 제휴",
  sponsor: "직접 스폰서",
  etc: "기타",
};

export const CATEGORY_LABELS: Record<string, string> = {
  api: "API / 데이터",
  domain: "도메인",
  infra: "인프라 / 클라우드",
  marketing: "마케팅 / 홍보",
  tool: "SaaS / 도구",
  etc: "기타",
};
