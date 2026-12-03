/**
 * fastInfo · 前端 cron 时区工具
 * =============================
 * 后端 cron_expr 统一存 **UTC**（与 scheduler 的 datetime.now(timezone.utc) 对齐）。
 * 但用户口述 / 界面显示都是 **北京时间**。
 *
 * 旧代码直接把 cron 的小时当本地小时用：
 *   后端返回 "0 4 * * *"（= 北京 12 点）
 *   → 前端 parseCronToFreq 得到 hour=4 → 界面显示「每天 4:00」
 *   → 用户改一下再保存 → buildCronExpr 写回 "0 4 * * *"（还是 12 点，但显示是 4 点）
 *   结果：用户说 12 点，界面显示 4 点，更像是「跑成早上」。
 *
 * 本模块负责：**UTC ↔ 北京时间** 的双向转换，页面展示与回写都用它。
 */

/** 后端 cron 用的时区偏移（小时）。fastInfo 全站按北京时间理解用户输入。 */
export const CST_OFFSET_HOURS = 8

/** 北京时间小时 → UTC 小时（0-23） */
export function cstHourToUtc(hour: number): number {
  return (Math.trunc(hour) - CST_OFFSET_HOURS + 24) % 24
}

/** UTC 小时 → 北京时间小时（0-23） */
export function utcHourToCst(hour: number): number {
  return (Math.trunc(hour) + CST_OFFSET_HOURS) % 24
}

/**
 * 把后端 cron 里的 UTC 小时换算成北京时间小时。
 * 非 "M H * * *" 形态（interval / 每周 等）原样返回。
 */
export function cronUtcHourToCst(cron: string | undefined | null): number | null {
  if (!cron || typeof cron !== 'string') return null
  const parts = cron.trim().split(/\s+/)
  if (parts.length !== 5) return null
  const m = /^(\d+)\s+(\d+)\s+\*\s+\*\s+\*$/.exec(cron.trim())
  if (!m) return null
  return utcHourToCst(parseInt(m[2], 10))
}

/**
 * 把用户选的北京时间小时写回后端的 UTC cron。
 */
export function cstHourToUtcCron(minute: number, cstHour: number): string {
  return `${Math.trunc(minute)} ${cstHourToUtc(cstHour)} * * *`
}

/** 频率标签：给列表页用。优先 interval，其次把 UTC cron 显示成北京时间。 */
export function scheduleLabel(sub: {
  interval_min?: number
  cron_expr?: string | null
}): string {
  if (sub.interval_min && sub.interval_min > 0) return `每 ${sub.interval_min}m`
  const cron = (sub.cron_expr || '').trim()
  if (!cron) return '定时'
  if (cron === '* * * * *') return '实时'
  const m = /^(\d+)\s+(\d+)\s+\*\s+\*\s+\*$/.exec(cron)
  if (m) {
    const minute = parseInt(m[1], 10)
    const hour = utcHourToCst(parseInt(m[2], 10))
    return `每天 ${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`
  }
  return cron
}
