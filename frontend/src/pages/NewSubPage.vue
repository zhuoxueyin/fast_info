<template>
  <div class="max-w-2xl mx-auto pb-12">
    <div class="flex items-center gap-3 mb-6">
      <h1 class="text-2xl font-bold text-slate-900">{{ isEdit ? '编辑频道' : '订刊 · 新增频道' }}</h1>
      <button class="text-slate-400 hover:text-slate-700 text-xl leading-none" @click="$router.back()">×</button>
    </div>

    <div class="flex items-center mb-8 text-sm">
      <span :class="step >= 1 ? 'text-emerald-600 font-medium' : 'text-slate-400'">1. 一句话情报</span>
      <span class="mx-2 text-slate-300">→</span>
      <span :class="step >= 2 ? 'text-emerald-600 font-medium' : 'text-slate-400'">2. 调整规则</span>
      <span class="mx-2 text-slate-300">→</span>
      <span :class="step >= 3 ? 'text-emerald-600 font-medium' : 'text-slate-400'">3. 保存频道</span>
    </div>

    <!-- Step 1: 描述意图 -->
    <div v-show="step === 1" class="min-h-[320px]">
      <section class="bg-white rounded-xl border border-slate-200 p-6">
        <label class="text-sm font-medium text-slate-700 mb-2 block">
          用一句话描述你要订阅的情报<span class="text-rose-500">*</span>
        </label>
        <n-input
          v-model:value="nl"
          type="textarea"
          placeholder="例如：每天 9 点推送 AI 大模型和机器人最新进展"
          :autosize="{ minRows: 3, maxRows: 5 }"
          :status="nlError ? 'error' : undefined"
          :disabled="generating"
        />
        <p class="text-xs mt-2" :class="nlError ? 'text-rose-500' : 'text-slate-400'">
          {{ nlError || '系统会自动识别时间、关键词、分类和推送频率，生成一本情报频道。' }}
        </p>

        <div class="mt-6 flex flex-wrap gap-2">
          <span class="text-xs text-slate-400 self-center">试试：</span>
          <button
            v-for="ex in examples"
            :key="ex"
            class="text-xs px-3 py-1 rounded-full border border-slate-200 text-slate-600 hover:border-emerald-400 hover:text-emerald-600 transition"
            :disabled="generating"
            @click="nl = ex"
          >
            {{ ex }}
          </button>
        </div>
      </section>

      <div class="flex gap-3 mt-6">
        <n-button class="!flex-1" :disabled="generating" @click="$router.back()">取消</n-button>
        <n-button type="primary" class="!flex-1" :loading="generating" @click="onGenerate">生成频道规则</n-button>
      </div>
      <p v-if="generating" class="text-center text-xs text-slate-400 mt-4">正在理解你的意图，请稍候…</p>
    </div>

    <!-- Step 2: 调整规则 -->
    <div v-show="step === 2" class="min-h-[320px]">
      <section class="bg-emerald-50 rounded-xl border border-emerald-100 p-5 mb-5">
        <div class="text-sm font-medium text-emerald-800 mb-1">已识别你的意图</div>
        <div class="text-slate-700">{{ nl }}</div>
      </section>

      <section class="bg-white rounded-xl border border-slate-200 p-5 mb-4">
        <label class="text-sm font-medium text-slate-700 mb-2 block">频道名称</label>
        <n-input v-model:value="form.title" placeholder="给频道起个名字" maxlength="30" show-count />
      </section>

      <section class="bg-white rounded-xl border border-slate-200 p-5 mb-4">
        <label class="text-sm font-medium text-slate-700 mb-2 block">关键词</label>
        <n-input v-model:value="keywordText" placeholder="用逗号分隔多个关键词" />
      </section>

      <section class="bg-white rounded-xl border border-slate-200 p-5 mb-4">
        <label class="text-sm font-medium text-slate-700 mb-3 block">分类</label>
        <div class="flex flex-wrap gap-2 mb-3">
          <button
            v-for="cat in l1List"
            :key="cat"
            class="text-sm px-3 py-1 rounded-full border transition"
            :class="form.categories_l1.includes(cat)
              ? 'bg-emerald-500 text-white border-emerald-500'
              : 'border-slate-300 text-slate-700 hover:border-emerald-400'"
            @click="toggleL1(cat)"
          >
            {{ cat }}
          </button>
        </div>
        <div v-if="availableL2.length" class="flex flex-wrap gap-2">
          <button
            v-for="l2 in availableL2"
            :key="l2"
            class="text-xs px-2 py-1 rounded-full border transition"
            :class="form.categories_l2.includes(l2)
              ? 'bg-blue-500 text-white border-blue-500'
              : 'border-slate-200 text-slate-600 hover:border-blue-300'"
            @click="toggleL2(l2)"
          >
            {{ l2 }}
          </button>
        </div>
      </section>

      <section class="bg-white rounded-xl border border-slate-200 p-5 mb-4">
        <label class="text-sm font-medium text-slate-700 mb-3 block">推送频率</label>
        <div class="flex gap-2 items-center flex-wrap">
          <n-select v-model:value="form.freq_mode" :options="freqOptions" class="!w-28" />

          <template v-if="form.freq_mode === 'daily'">
            <n-input-number v-model:value="form.hour" :min="0" :max="23" class="!w-20" />
            <span class="text-slate-500">:</span>
            <n-input-number v-model:value="form.minute" :min="0" :max="59" :step="5" class="!w-20" />
            <span class="text-xs text-slate-500">{{ dailyHint }}</span>
          </template>

          <template v-else-if="form.freq_mode === 'weekly'">
            <n-select v-model:value="form.weeklyDay" :options="weekdayOptions" class="!w-24" />
            <n-input-number v-model:value="form.hour" :min="0" :max="23" class="!w-20" />
            <span class="text-slate-500">:</span>
            <n-input-number v-model:value="form.minute" :min="0" :max="59" :step="5" class="!w-20" />
            <span class="text-xs text-slate-500">{{ weeklyHint }}</span>
          </template>

          <template v-else-if="form.freq_mode === 'interval'">
            <n-input-number
              v-model:value="form.interval_min"
              :min="10" :max="1440" :step="10"
              class="!w-24"
            />
            <span class="text-xs text-slate-500">每 {{ form.interval_min }} 分钟一次</span>
          </template>

          <template v-else>
            <span class="text-xs text-slate-500">有新内容立即推送</span>
          </template>
        </div>
      </section>

      <section class="bg-white rounded-xl border border-slate-200 p-5 mb-4">
        <label class="text-sm font-medium text-slate-700 mb-2 block">最多推送</label>
        <div class="flex items-center gap-2">
          <button
            class="w-9 h-9 rounded-lg border border-slate-300 text-slate-600 hover:bg-slate-50 disabled:opacity-40"
            :disabled="form.max_items <= 1"
            @click="form.max_items = Math.max(1, form.max_items - 1)"
          >−</button>
          <span class="w-12 text-center text-lg font-semibold text-slate-900">{{ form.max_items }}</span>
          <button
            class="w-9 h-9 rounded-lg border border-slate-300 text-slate-600 hover:bg-slate-50 disabled:opacity-40"
            :disabled="form.max_items >= 50"
            @click="form.max_items = Math.min(50, form.max_items + 1)"
          >+</button>
          <span class="text-sm text-slate-600">条/次</span>
        </div>
      </section>

      <section class="bg-white rounded-xl border border-slate-200 p-5 mb-4">
        <div class="flex items-baseline justify-between mb-3">
          <label class="text-sm font-medium text-slate-700 block">推送渠道</label>
          <span class="text-xs text-slate-400">按本订阅配置 · 仅显示 Settings 已就绪的渠道</span>
        </div>
        <n-checkbox-group v-model:value="form.channels" class="!flex !flex-col !gap-2">
          <n-checkbox
            v-for="ch in availableChannels"
            :key="ch.name"
            :value="ch.name"
          >
            {{ ch.label }}
          </n-checkbox>
        </n-checkbox-group>
        <p v-if="!availableChannels.length" class="text-xs text-rose-500 mt-2">
          当前没配任何推送渠道,请到「我的 / 设置」配置邮箱、飞书等。
        </p>

        <!-- 飞书:从已配置群里多选,本订阅只推到勾选的群 -->
        <div
          v-if="form.channels.includes('feishu')"
          class="mt-4 pt-4 border-t border-slate-100"
        >
          <div class="flex items-baseline justify-between mb-2">
            <label class="text-sm font-medium text-slate-700">飞书推送群</label>
            <span class="text-xs text-slate-400">从已配置机器人中选择</span>
          </div>
          <n-checkbox-group
            v-if="feishuOptions.length"
            v-model:value="form.feishu_targets"
            class="!flex !flex-col !gap-2"
          >
            <n-checkbox
              v-for="hook in feishuOptions"
              :key="hook.name"
              :value="hook.name"
            >
              {{ hook.name }}
            </n-checkbox>
          </n-checkbox-group>
          <p v-else class="text-xs text-amber-600">
            尚未配置飞书机器人,请先到「我的」添加群 webhook。
          </p>
          <p v-if="feishuOptions.length && !form.feishu_targets.length" class="text-xs text-slate-400 mt-2">
            未勾选时将推送到全部已配置群。
          </p>
          <div v-if="feishuOptions.length" class="flex gap-2 mt-2">
            <n-button size="tiny" quaternary @click="form.feishu_targets = feishuOptions.map(h => h.name)">
              全选
            </n-button>
            <n-button size="tiny" quaternary @click="form.feishu_targets = []">
              清空
            </n-button>
          </div>
        </div>
      </section>

      <div class="flex gap-3 mt-6">
        <n-button v-if="isEdit" type="error" ghost @click="onDelete">
          删除订阅
        </n-button>
        <n-button class="!flex-1" @click="onCancel">
          {{ isEdit ? '取消' : '上一步' }}
        </n-button>
        <n-button type="primary" class="!flex-1" :loading="saving" @click="onSave">
          {{ isEdit ? '保存修改' : '保存频道' }}
        </n-button>
      </div>
    </div>

    <!-- 删除确认弹窗(仅编辑模式) -->
    <n-modal
      v-model:show="showDeleteConfirm"
      preset="card"
      title="删除订阅"
      style="max-width: 420px"
      :bordered="false"
    >
      <p class="text-sm text-slate-600 mb-4">
        确定要删除这个订阅吗?删除后无法恢复,推送历史也会被清理。
      </p>
      <div class="flex gap-2 justify-end">
        <n-button @click="showDeleteConfirm = false">取消</n-button>
        <n-button type="error" :loading="deleting" @click="confirmDelete">
          确认删除
        </n-button>
      </div>
    </n-modal>

    <!-- Step 3: 完成 (仅新建模式) -->
    <div v-if="!isEdit" v-show="step === 3" class="text-center py-12 min-h-[320px]">
      <div class="w-16 h-16 rounded-full bg-emerald-100 text-emerald-600 flex items-center justify-center text-3xl mx-auto mb-4">✓</div>
      <h2 class="text-xl font-bold text-slate-900 mb-2">频道已创建</h2>
      <p class="text-slate-500 mb-8">系统会按你设置的规则自动推送相关情报。</p>
      <div class="flex gap-3 justify-center">
        <n-button @click="$router.push('/me/subs')">查看我的频道</n-button>
        <n-button type="primary" @click="resetAndNew">继续订刊</n-button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  NInput, NInputNumber, NButton, NSelect, NCheckbox, NCheckboxGroup, NModal, useMessage,
} from 'naive-ui'
import { parseSub, createSub, getSub, patchSub, deleteSub, api } from '@/lib/api'
import { cstHourToUtc, utcHourToCst } from '@/lib/cronTz'

const route = useRoute()
const router = useRouter()
const msg = useMessage()

// 路由参数 id 存在 → 编辑模式;否则 → 新建模式
const subId = computed(() => (route.params.id as string) || '')
const isEdit = computed(() => !!subId.value)

const step = ref(1)
const nl = ref('')
const generating = ref(false)
const saving = ref(false)
// 删除订阅(仅编辑模式可见)
const showDeleteConfirm = ref(false)
const deleting = ref(false)

// Day 7:从后端 /notifier/channels 读,只展示 available=true 的渠道(default 数组同步)
// 单一来源:用户 settings 没配的渠道,前端压根不显示
// Day 13:附带 feishu_webhooks,供订阅实例勾选具体飞书群
type BackendChannel = {
  name: string
  label: string
  required_fields: string[]
  available: boolean
}
type FeishuOption = { name: string; webhook: string }
const availableChannels = ref<BackendChannel[]>([])
const defaultChannels = ref<string[]>(['inbox'])
const feishuOptions = ref<FeishuOption[]>([])

async function loadDefaultChannels(): Promise<string[]> {
  try {
    const r: any = await api('/notifier/channels')
    availableChannels.value = Array.isArray(r?.channels)
      ? r.channels.filter((ch: BackendChannel) => ch.available)
      : []
    // 默认值:后端告诉前端 user.default_channels 是什么(已经按 available 过滤)
    const ch = Array.isArray(r?.default_channels) && r.default_channels.length
      ? r.default_channels
      : ['inbox']
    defaultChannels.value = ch
    feishuOptions.value = Array.isArray(r?.feishu_webhooks)
      ? r.feishu_webhooks.filter((h: any) => h?.name && h?.webhook)
      : []
    return ch
  } catch {
    // 静默失败,保留兜底
    return defaultChannels.value
  }
}

// 编辑模式: 直接把订阅数据灌进表单,不走 parseSub 路径
function applyExistingSub(sub: any) {
  nl.value = sub.nl_query || ''
  form.value.title = sub.title || ''
  form.value.keywords = Array.isArray(sub.keywords) ? sub.keywords.map(String) : []
  form.value.categories_l1 = Array.isArray(sub.categories_l1) ? sub.categories_l1.map(String) : []
  form.value.categories_l2 = Array.isArray(sub.categories_l2) ? sub.categories_l2.map(String) : []
  form.value.max_items = Number.isFinite(sub.max_items) ? Number(sub.max_items) : 10
  form.value.channels = Array.isArray(sub.channels) && sub.channels.length
    ? [...sub.channels]
    : [...defaultChannels.value]
  // 飞书群:编辑时用订阅已存目标;空则视为全部
  if (Array.isArray(sub.feishu_targets) && sub.feishu_targets.length) {
    form.value.feishu_targets = sub.feishu_targets.map(String)
  } else if ((form.value.channels || []).includes('feishu')) {
    form.value.feishu_targets = feishuOptions.value.map(h => h.name)
  } else {
    form.value.feishu_targets = []
  }
  const freq = parseCronToFreq(sub.cron_expr)
  form.value.freq_mode = freq.mode
  form.value.hour = freq.hour
  form.value.minute = freq.minute
  form.value.weeklyDay = freq.weeklyDay
  form.value.interval_min = sub.interval_min && Number(sub.interval_min) > 0
    ? Number(sub.interval_min)
    : freq.interval_min
}

onMounted(async () => {
  await loadDefaultChannels()
  if (isEdit.value) {
    // 编辑模式: 跳过 Step 1,直接进 Step 2,并预填所有字段
    try {
      const sub: any = await getSub(subId.value)
      applyExistingSub(sub)
      step.value = 2
    } catch (e: any) {
      msg.error(e?.data?.detail || '加载频道失败')
      router.replace('/me/subs')
    }
  } else {
    // 新建模式: 用默认渠道初始化表单；支持首页「订成频道」带入 ?nl=
    form.value.channels = [...defaultChannels.value]
    form.value.feishu_targets = form.value.channels.includes('feishu')
      ? feishuOptions.value.map(h => h.name)
      : []
    const qNl = typeof route.query.nl === 'string' ? route.query.nl.trim() : ''
    if (qNl) nl.value = qNl
  }
})

const examples = [
  '每天 9 点推送 AI 大模型和机器人最新进展',
  '每周一早 8 点汇总科技融资资讯',
  '实时推送世界杯相关体育新闻',
  '每天下午 6 点汇总新能源和自动驾驶动态',
]

const l1List = ['科技', 'AI', '体育', '娱乐', '动漫', '游戏', '财经', '汽车', '其他']
const l2Map: Record<string, string[]> = {
  科技: ['互联网', '硬件', '数码评测', '科技融资', '开源'],
  AI: ['大模型', 'AI芯片', 'AI应用', 'AI框架', '机器人'],
  体育: ['足球', '篮球', '电竞'],
  娱乐: ['影视', '音乐', '综艺', '动漫'],
  财经: ['宏观', 'A股', '美股', '港股', '币圈', '创业'],
  汽车: ['新能源', '自动驾驶', '新势力', '传统车企'],
  其他: ['其他'],
}

type FreqMode = 'realtime' | 'daily' | 'weekly' | 'interval'

function defaultForm() {
  return {
    title: '',
    keywords: [] as string[],
    categories_l1: [] as string[],
    categories_l2: [] as string[],
    freq_mode: 'daily' as FreqMode,
    hour: 9,
    minute: 0,
    weeklyDay: 1,
    interval_min: 60,
    max_items: 10,
    channels: ['inbox'] as string[],
    feishu_targets: [] as string[],
  }
}

const form = ref(defaultForm())

const freqOptions = [
  { label: '实时', value: 'realtime' },
  { label: '每天', value: 'daily' },
  { label: '每周', value: 'weekly' },
  { label: '每隔', value: 'interval' },
]

const weekdayOptions = [
  { label: '周一', value: 1 },
  { label: '周二', value: 2 },
  { label: '周三', value: 3 },
  { label: '周四', value: 4 },
  { label: '周五', value: 5 },
  { label: '周六', value: 6 },
  { label: '周日', value: 0 },
]

const nlError = ref('')
function validateNL() {
  if (!nl.value.trim()) {
    nlError.value = '请输入你想关注的内容'
    return false
  }
  nlError.value = ''
  return true
}
watch(nl, () => { if (nlError.value) validateNL() })

const keywordText = computed({
  get: () => form.value.keywords.join(', '),
  set: (v: string) => {
    form.value.keywords = v.split(/[,，\s]+/).filter(Boolean)
  },
})

const availableL2 = computed(() => {
  const set = new Set<string>()
  for (const l1 of form.value.categories_l1) {
    for (const l2 of l2Map[l1] || []) set.add(l2)
  }
  return Array.from(set)
})

function pad2(n: number): string {
  return String(n).padStart(2, '0')
}

const dailyHint = computed(() => `每天 ${pad2(form.value.hour)}:${pad2(form.value.minute)}`)
const weeklyHint = computed(() => {
  const w = weekdayOptions.find(o => o.value === form.value.weeklyDay)?.label || '周一'
  return `每周${w} ${pad2(form.value.hour)}:${pad2(form.value.minute)}`
})

function parseCronToFreq(cron: string | undefined | null): {
  mode: FreqMode
  hour: number
  minute: number
  weeklyDay: number
  interval_min: number
} {
  const fallback = { mode: 'daily' as FreqMode, hour: 9, minute: 0, weeklyDay: 1, interval_min: 60 }
  if (!cron || typeof cron !== 'string') return fallback
  const c = cron.trim()
  // */5 * * * * → 实时
  const m1 = c.match(/^\*\/(\d+)\s+\*\s+\*\s+\*\s+\*$/)
  if (m1) {
    return { mode: 'realtime', hour: 9, minute: 0, weeklyDay: 1, interval_min: parseInt(m1[1]) || 5 }
  }
  // * * * * * → 间隔 60 分钟
  if (c === '* * * * *') {
    return { mode: 'interval', hour: 9, minute: 0, weeklyDay: 1, interval_min: 60 }
  }
  // 0 */N * * * → 每 N 小时 → 间隔 N*60 分钟
  const m2 = c.match(/^(\d+)\s+\*\/(\d+)\s+\*\s+\*\s+\*$/)
  if (m2) {
    const stepHours = parseInt(m2[2]) || 1
    return { mode: 'interval', hour: 0, minute: parseInt(m2[1]) || 0, weeklyDay: 1, interval_min: stepHours * 60 }
  }
  // 标准 5 段
  const parts = c.split(/\s+/)
  if (parts.length === 5) {
    const mm = parseInt(parts[0])
    const hh = parseInt(parts[1])
    const dow = parts[4]
    if (Number.isNaN(mm) || Number.isNaN(hh)) return fallback
    if (dow === '*') {
      // ⚠️ cron 存的是 UTC,界面要显示北京时间 → 后端「0 4 * * *」= 北京 12 点
      return { mode: 'daily', hour: utcHourToCst(hh), minute: mm, weeklyDay: 1, interval_min: 60 }
    }
    const dowNum = parseInt(dow)
    if (!Number.isNaN(dowNum)) {
      return { mode: 'weekly', hour: utcHourToCst(hh), minute: mm, weeklyDay: dowNum, interval_min: 60 }
    }
  }
  return fallback
}

function buildCronExpr(): string {
  const h = Number.isFinite(form.value.hour) ? form.value.hour : 9
  const m = Number.isFinite(form.value.minute) ? form.value.minute : 0
  if (form.value.freq_mode === 'realtime') {
    return '*/5 * * * *'
  }
  if (form.value.freq_mode === 'daily') {
    // 界面是北京时间,后端 cron 存 UTC → 写回要减 8 小时
    return `${m} ${cstHourToUtc(h)} * * *`
  }
  if (form.value.freq_mode === 'weekly') {
    return `${m} ${cstHourToUtc(h)} * * ${form.value.weeklyDay}`
  }
  // interval: 用每分钟跑的兜底 cron，真正间隔由 interval_min 控制
  return '* * * * *'
}

function buildIntervalMin(): number {
  // interval 模式:用表单值
  if (form.value.freq_mode === 'interval') return form.value.interval_min || 60
  // realtime:5 分钟一查(实时推送)
  if (form.value.freq_mode === 'realtime') return form.value.interval_min || 5
  // daily / weekly:由 cron 控制,interval_min=0 让 _next_run_simple 走 cron 分支
  // (避免 daily 订阅被强制每 N 分钟跑一次,把 lookback 压成 1~2h)
  return 0
}

function toggleL1(cat: string) {
  const i = form.value.categories_l1.indexOf(cat)
  if (i >= 0) {
    form.value.categories_l1.splice(i, 1)
    form.value.categories_l2 = form.value.categories_l2.filter(
      l2 => !(l2Map[cat] || []).includes(l2),
    )
  } else {
    form.value.categories_l1.push(cat)
  }
}
function toggleL2(l2: string) {
  const i = form.value.categories_l2.indexOf(l2)
  if (i >= 0) form.value.categories_l2.splice(i, 1)
  else form.value.categories_l2.push(l2)
}

function applyParsed(parsed: any) {
  const safe = parsed && typeof parsed === 'object' ? parsed : {}
  const next = defaultForm()
  next.title = typeof safe.title === 'string' ? safe.title : ''
  next.keywords = Array.isArray(safe.keywords) ? safe.keywords.map(String) : []
  next.categories_l1 = Array.isArray(safe.categories_l1) ? safe.categories_l1.map(String) : []
  next.categories_l2 = Array.isArray(safe.categories_l2) ? safe.categories_l2.map(String) : []
  // 优先 interval_min(后端兜底后:用户说「每隔 N 小时」应返回 interval_min)
  const parsedInterval = Number.isFinite(safe.interval_min) && safe.interval_min > 0
    ? Number(safe.interval_min)
    : 0
  if (parsedInterval > 0) {
    next.freq_mode = 'interval'
    next.interval_min = parsedInterval
    next.hour = 9
    next.minute = 0
  } else {
    // 没 interval_min 才从 cron_expr 推 daily/weekly
    const freq = parseCronToFreq(safe.cron_expr)
    next.freq_mode = freq.mode
    next.hour = freq.hour
    next.minute = freq.minute
    next.weeklyDay = freq.weeklyDay
    next.interval_min = freq.interval_min
  }
  next.max_items = Number.isFinite(safe.max_items) ? Number(safe.max_items) : 10
  // channels / feishu_targets 保留用户已在页面上选好的，不被 AI 解析覆盖
  next.channels = form.value.channels && form.value.channels.length
    ? [...form.value.channels]
    : [...defaultChannels.value]
  next.feishu_targets = form.value.feishu_targets?.length
    ? [...form.value.feishu_targets]
    : (next.channels.includes('feishu') ? feishuOptions.value.map(h => h.name) : [])
  form.value = next
}

// 勾选飞书时默认全选已配置群;取消飞书时清空目标
watch(
  () => [...form.value.channels],
  (chs, prev) => {
    const had = (prev || []).includes('feishu')
    const has = chs.includes('feishu')
    if (has && !had) {
      if (!form.value.feishu_targets.length && feishuOptions.value.length) {
        form.value.feishu_targets = feishuOptions.value.map(h => h.name)
      }
    } else if (!has && had) {
      form.value.feishu_targets = []
    }
  },
)

async function onGenerate() {
  if (!validateNL()) return
  generating.value = true
  try {
    let parsed: any
    try {
      parsed = await parseSub(nl.value.trim())
    } catch (e: any) {
      console.error('[NewSubPage] parseSub failed:', e)
      msg.error(e?.data?.detail || e?.message || '生成失败，请重试')
      return
    }
    if (!parsed || typeof parsed !== 'object') {
      msg.error('解析结果异常，请重试')
      return
    }
    applyParsed(parsed)
    step.value = 2
  } finally {
    generating.value = false
  }
}

async function onSave() {
  if (!form.value.title.trim()) {
    msg.warning('请给频道起个名字')
    return
  }
  saving.value = true
  try {
    const body = {
      title: form.value.title,
      nl_query: nl.value.trim(),
      keywords: form.value.keywords,
      categories_l1: form.value.categories_l1,
      categories_l2: form.value.categories_l2,
      max_items: form.value.max_items,
      channels: form.value.channels,
      feishu_targets: form.value.channels.includes('feishu')
        ? [...form.value.feishu_targets]
        : [],
      cron_expr: buildCronExpr(),
      interval_min: buildIntervalMin(),
    }
    if (isEdit.value) {
      // 编辑模式: PATCH 后直接回列表,不走 Step 3 成功页
      await patchSub(subId.value, body)
      msg.success('频道已更新')
      router.replace('/me/subs')
    } else {
      await createSub(body)
      step.value = 3
    }
  } catch (e: any) {
    msg.error(e?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

async function resetAndNew() {
  // "再建一个"前先拉一次最新默认渠道,保证下一次订阅用的是最新设置
  await loadDefaultChannels()
  nl.value = ''
  form.value = defaultForm()
  form.value.channels = [...defaultChannels.value]
  form.value.feishu_targets = form.value.channels.includes('feishu')
    ? feishuOptions.value.map(h => h.name)
    : []
  step.value = 1
}

function onCancel() {
  if (isEdit.value) {
    // 编辑模式: 取消直接回列表,不做任何修改
    router.replace('/me/subs')
  } else {
    // 新建模式: 返回 Step 1 描述意图
    step.value = 1
  }
}

function onDelete() {
  // 先弹确认弹窗(防误触)
  showDeleteConfirm.value = true
}

async function confirmDelete() {
  if (!subId.value || deleting.value) return
  deleting.value = true
  try {
    await deleteSub(subId.value)
    msg.success('订阅已删除')
    showDeleteConfirm.value = false
    router.replace('/me/subs')
  } catch (e: any) {
    msg.error(e?.data?.detail || '删除失败')
  } finally {
    deleting.value = false
  }
}
</script>
