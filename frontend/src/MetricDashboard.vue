<script setup>
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref } from 'vue'
import { Button } from 'frappe-ui'
import { dashboardMetrics } from './dashboardMetrics'
import MetricGrowth from './MetricGrowth.vue'

const MetricDashboardChart = defineAsyncComponent(() => import('./MetricDashboardChart.vue'))
const props = defineProps({ metric: String, api: Function, formatAmount: Function, formatDate: Function })
defineEmits(['back'])
const report = ref(null), loading = ref(true), error = ref('')
const metadata = computed(() => dashboardMetrics[props.metric])
let alive = true

async function load() {
  loading.value = true
  error.value = ''
  try {
    const result = await props.api('dashboard_metric_detail', { metric: props.metric })
    if (!alive) return
    if (typeof result?.available !== 'boolean') throw new Error('Invalid metric dashboard')
    report.value = result
  } catch (_) {
    if (alive) error.value = 'Could not load this dashboard.'
  } finally {
    if (alive) loading.value = false
  }
}
onMounted(load)
onBeforeUnmount(() => { alive = false })

const isOverdue = computed(() => props.metric === 'overdue')
const isMonthly = computed(() => ['sales', 'expenses'].includes(props.metric))
const breakdowns = computed(() => report.value?.breakdowns || [])
const selectedBreakdown = ref('')
const chartBreakdowns = computed(() => breakdowns.value.filter(section => section.available &&
  section.items?.some(row => number(isOverdue.value ? row.count : row.amount) !== null)))
const breakdownChart = computed(() => chartBreakdowns.value.find(section => section.key === selectedBreakdown.value) || chartBreakdowns.value[0])
const ages = computed(() => report.value?.ageing?.items || [])
const invoices = computed(() => report.value?.invoices?.items || [])
const totals = computed(() => report.value?.totals || [])
const summaryCountLabel = computed(() => ({
  overdue: 'Overdue invoices',
  credit: 'Unpaid invoices',
  sales: 'Invoices and returns',
  expenses: 'Expense accounts with entries',
})[props.metric])
const summaryCount = computed(() => {
  if (props.metric !== 'expenses') return report.value?.count
  const accounts = breakdowns.value.find(section => section.key === 'account')
  if (!accounts?.available || totals.value.some(entry => entry.available === false)) return null
  return accounts.items.length
})
const summaryAmountLabel = computed(() => isMonthly.value ? metadata.value.label : 'Outstanding balance')

const comparisonBasis = computed(() => {
  const date = report.value?.comparison_date
  return [metadata.value.basis, date ? props.formatDate(date) : ''].filter(Boolean).join(' · ')
})

function amount(value, currency='') {
  if (value === null || value === undefined || value === '') return '—'
  return [currency, props.formatAmount(value)].filter(Boolean).join(' ')
}
function number(value) {
  if (value === null || value === undefined || value === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}
function deskLink(value) {
  return typeof value === 'string' && /^\/(?:app|desk)\//.test(value) ? value : undefined
}
const trend = computed(() => (report.value?.trend?.items || [])
  .map(series => ({
    ...series,
    chart: series.points.map(point => ({ label: props.formatDate(point.date), value: number(point.amount) }))
      .filter(point => point.value !== null),
  }))
  .filter(series => series.chart.length))

const ageChart = computed(() => {
  const counts = new Map()
  for (const row of ages.value) {
    const current = counts.get(row.key) || { label: row.label, value: 0 }
    current.value += number(row.count) ?? 0
    counts.set(row.key, current)
  }
  return [...counts.values()]
})

const breakdownCharts = computed(() => {
  const groups = new Map()
  for (const row of breakdownChart.value?.items || []) {
    const value = number(isOverdue.value ? row.count : row.amount)
    if (value === null) continue
    const key = JSON.stringify([row.company, row.currency])
    if (!groups.has(key)) groups.set(key, { key, company: row.company, currency: row.currency, points: [] })
    groups.get(key).points.push({ label: row.label, value })
  }
  return [...groups.values()].map(group => ({
    ...group, points: group.points.sort((left, right) => Math.abs(right.value) - Math.abs(left.value)).slice(0, 8),
  }))
})
</script>

<template>
  <div class="min-h-0 flex-1 overflow-y-auto px-4 py-6 sm:px-6">
    <div class="mx-auto min-w-0 max-w-6xl space-y-6">
      <div>
        <Button variant="ghost" icon-left="arrow-left" @click="$emit('back')">Dashboard</Button>
        <h1 class="mt-3 text-2xl font-semibold">{{ metadata.title }}</h1>
        <p v-if="report?.date" class="mt-1 text-sm text-gray-600">
          {{ isMonthly ? [report.start_date && formatDate(report.start_date), formatDate(report.date)].filter(Boolean).join(' – ') : 'As of ' + formatDate(report.date) }}
        </p>
      </div>
      <p v-if="loading" role="status" class="text-sm text-gray-500">Loading dashboard…</p>
      <div v-else-if="error" role="alert" class="flex items-center gap-2 text-sm text-gray-600">{{ error }} <Button size="sm" @click="load">Retry</Button></div>
      <p v-else-if="!report?.available" class="text-sm text-gray-600">Unavailable with your current accounting access.</p>
      <template v-else>
        <section :aria-label="isOverdue ? 'Overdue summary' : metadata.title + ' summary'" class="grid gap-3 sm:grid-cols-2 sm:gap-4">
          <dl class="min-w-0 rounded-lg border border-gray-200 bg-white px-5 py-4" :class="{'order-last': !isOverdue}">
            <dt class="text-sm font-medium text-gray-600">{{ summaryCountLabel }}</dt>
            <dd v-if="summaryCount !== null && summaryCount !== undefined" class="mt-2 flex flex-wrap items-baseline gap-2">
              <span class="text-2xl font-semibold tabular-nums text-gray-900">{{ formatAmount(summaryCount) }}</span>
              <MetricGrowth v-if="isOverdue" :value="report.change_pct" :basis="comparisonBasis" :lower-is-better="metadata.lowerIsBetter"/>
            </dd>
            <dd v-else class="mt-2 text-sm text-gray-600">Unavailable</dd>
          </dl>
          <dl class="min-w-0 rounded-lg border border-gray-200 bg-white px-5 py-4">
            <dt class="text-sm font-medium text-gray-600">{{ summaryAmountLabel }}</dt>
            <dd v-for="entry in totals" :key="entry.company + ':' + entry.currency" class="mt-2">
              <p v-if="totals.length > 1 && entry.company" class="mb-1 break-words text-xs text-gray-600">{{ entry.company }}</p>
              <div v-if="entry.available !== false" class="flex flex-wrap items-baseline gap-x-2">
                <span v-if="entry.currency" class="text-sm text-gray-600">{{ entry.currency }}</span>
                <span class="break-words text-2xl font-semibold tabular-nums text-gray-900">{{ formatAmount(entry.amount) }}</span>
                <MetricGrowth :value="entry.change_pct" :basis="comparisonBasis" :lower-is-better="metadata.lowerIsBetter"/>
              </div>
              <p v-else class="text-sm text-gray-600">Unavailable</p>
            </dd>
            <dd v-if="!totals.length" class="mt-2 text-sm text-gray-600">
              {{ report.omitted_currency_count ? 'Unavailable' : 'No outstanding balance' }}
            </dd>
          </dl>
        </section>

        <p v-if="report.omitted_currency_count" class="text-sm text-gray-600">{{ report.omitted_currency_count }} invoices omitted from amount totals because their account currency is missing.</p>

        <section v-if="trend.length" class="min-w-0 space-y-5 rounded-lg border border-gray-200 bg-white p-5" aria-labelledby="metric-trend">
          <h2 id="metric-trend" class="font-semibold">Daily {{ metadata.label.toLowerCase() }}</h2>
          <div v-for="series in trend" :key="series.company + ':' + series.currency" class="min-w-0">
            <h3 class="text-sm font-medium text-gray-600">{{ [series.company, series.currency].filter(Boolean).join(' · ') }}</h3>
            <MetricDashboardChart kind="trend" :points="series.chart" :unit="series.currency" :label="metadata.label" :format-amount="formatAmount"/>
            <details class="text-sm">
              <summary class="cursor-pointer text-gray-600">Daily values</summary>
              <table class="mt-2 w-full text-sm">
                <thead><tr><th scope="col" class="py-2 text-left">Date</th><th scope="col" class="py-2 text-right">{{ metadata.label }}</th></tr></thead>
                <tbody>
                  <tr v-for="point in series.points" :key="point.date">
                    <th scope="row" class="py-1 text-left font-normal">{{ formatDate(point.date) }}</th>
                    <td class="py-1 text-right tabular-nums">{{ amount(point.amount, series.currency) }}</td>
                  </tr>
                </tbody>
              </table>
            </details>
          </div>
        </section>
        <section v-else-if="isMonthly && report.trend?.available" class="rounded-lg border border-gray-200 bg-white p-5">
          <h2 class="font-semibold">Daily {{ metadata.label.toLowerCase() }}</h2>
          <p class="mt-3 text-sm text-gray-600">No transactions in this period.</p>
        </section>

        <section v-if="isOverdue && report.ageing" class="min-w-0 rounded-lg border border-gray-200 bg-white p-5" aria-labelledby="metric-ageing">
          <h2 id="metric-ageing" class="font-semibold">Invoice age</h2>
          <p class="mt-1 text-sm text-gray-600">Days since posting</p>
          <p v-if="!report.ageing.available" class="mt-3 text-sm text-gray-600">Unavailable with your current access.</p>
          <p v-else-if="!ages.length" class="mt-3 text-sm text-gray-600">No overdue invoices.</p>
          <template v-else>
            <MetricDashboardChart kind="bar" :points="ageChart" label="Invoices" :format-amount="formatAmount"/>
            <div class="overflow-x-auto">
              <table class="w-full text-sm">
                <thead><tr><th scope="col" class="py-2 text-left">Age</th><th scope="col" class="px-3 py-2 text-right">Invoices</th><th scope="col" class="py-2 text-right">Outstanding</th></tr></thead>
                <tbody class="divide-y divide-gray-100">
                  <tr v-for="row in ages" :key="row.key + ':' + row.currency">
                    <th scope="row" class="py-2 text-left font-normal">{{ row.label }}</th>
                    <td class="px-3 py-2 text-right tabular-nums">{{ formatAmount(row.count) }}</td>
                    <td class="py-2 text-right tabular-nums">{{ amount(row.amount, row.currency) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </template>
        </section>

        <section v-if="breakdownCharts.length" class="min-w-0 rounded-lg border border-gray-200 bg-white p-5" aria-labelledby="metric-breakdown-chart">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <h2 id="metric-breakdown-chart" class="font-semibold">Breakdown chart</h2>
            <label v-if="chartBreakdowns.length > 1" class="flex flex-wrap items-center gap-2 text-sm text-gray-700">
              Group by
              <select :value="breakdownChart.key" class="max-w-full rounded border border-gray-300 px-2 py-1" @change="selectedBreakdown=$event.target.value">
                <option v-for="option in chartBreakdowns" :key="option.key" :value="option.key">{{ option.label }}</option>
              </select>
            </label>
            <span v-else class="text-sm text-gray-600">{{ breakdownChart.label }}</span>
          </div>
          <div class="mt-3 space-y-3">
            <div v-for="group in breakdownCharts" :key="group.key" class="min-w-0">
              <p class="text-sm text-gray-600">{{ [group.company, group.currency].filter(Boolean).join(' · ') }}</p>
              <MetricDashboardChart kind="bar" :points="group.points" :unit="isOverdue ? '' : group.currency" :label="metadata.label" :format-amount="formatAmount"/>
            </div>
          </div>
        </section>

        <section v-for="section in breakdowns" :key="section.key" class="min-w-0 rounded-lg border border-gray-200 bg-white p-5">
          <h2 class="font-semibold">{{ section.label }}</h2>
          <p v-if="!section.available" class="mt-3 text-sm text-gray-600">Unavailable with your current access.</p>
          <p v-else-if="!section.items?.length" class="mt-3 text-sm text-gray-600">No matching entries.</p>
          <template v-else>
            <div class="mt-3 overflow-x-auto">
              <table class="w-full text-sm">
                <thead><tr><th scope="col" class="py-2 text-left">Name</th><th scope="col" class="px-3 py-2 text-left">Company</th><th v-if="isOverdue" scope="col" class="px-3 py-2 text-right">Invoices</th><th scope="col" class="py-2 text-right">{{ isOverdue ? 'Outstanding' : metadata.label }}</th></tr></thead>
                <tbody class="divide-y divide-gray-100">
                  <tr v-for="entry in section.items" :key="[entry.key, entry.company, entry.currency].join(':')">
                    <th scope="row" class="py-2 text-left font-normal"><a v-if="deskLink(entry.url)" :href="deskLink(entry.url)" class="text-blue-700 hover:underline">{{ entry.label }}</a><template v-else>{{ entry.label }}</template></th>
                    <td class="px-3 py-2 text-gray-600">{{ entry.company }}</td>
                    <td v-if="isOverdue" class="px-3 py-2 text-right tabular-nums">{{ amount(entry.count) }}</td>
                    <td class="whitespace-nowrap py-2 text-right tabular-nums">{{ amount(entry.amount, entry.currency) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </template>
        </section>

        <section v-if="report.invoices && ['sales', 'credit', 'overdue'].includes(metric)" class="min-w-0 rounded-lg border border-gray-200 bg-white p-5" aria-labelledby="metric-invoices">
          <h2 id="metric-invoices" class="font-semibold">{{ metric === 'sales' ? 'Sales invoice list' : isOverdue ? 'Overdue invoice list' : 'Outstanding invoice list' }}</h2>
          <p v-if="!report.invoices.available" class="mt-3 text-sm text-gray-600">Unavailable with your current invoice access.</p>
          <p v-else-if="!invoices.length" class="mt-3 text-sm text-gray-600">No matching invoices.</p>
          <template v-else>
            <p v-if="report.invoices.has_more" class="mt-2 text-sm text-gray-600">Showing the first {{ invoices.length }} invoices.</p>
            <div class="mt-3 overflow-x-auto">
              <table class="w-full text-sm">
                <thead><tr><th scope="col" class="py-2 text-left">Invoice</th><th scope="col" class="px-3 py-2 text-left">Posting date</th><th scope="col" class="px-3 py-2 text-left">Customer</th><th scope="col" class="py-2 text-right">{{ metric === 'sales' ? 'Net sales' : 'Outstanding' }}</th></tr></thead>
                <tbody class="divide-y divide-gray-100">
                  <tr v-for="row in invoices" :key="row.name">
                    <th scope="row" class="whitespace-nowrap py-2 text-left font-normal"><a v-if="deskLink(row.url)" :href="deskLink(row.url)" class="text-blue-700 hover:underline">{{ row.name }}</a><template v-else>{{ row.name }}</template></th>
                    <td class="whitespace-nowrap px-3 py-2">{{ formatDate(row.date) }}</td>
                    <td class="px-3 py-2">{{ row.party }}</td>
                    <td class="whitespace-nowrap py-2 text-right tabular-nums">{{ amount(row.amount, row.currency) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </template>
        </section>
      </template>
    </div>
  </div>
</template>
