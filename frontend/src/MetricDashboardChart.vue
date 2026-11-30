<script setup>
import { computed } from 'vue'
import { AreaChart, BarChart } from 'frappe-ui-charts/charts'

const props = defineProps({ points: Array, kind: String, unit: String, label: String, formatAmount: Function })
const compact = value => new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 }).format(value)
const valueAxis = computed(() => ({
  format: value => [props.unit, props.formatAmount(value)].filter(Boolean).join(' '),
  echartOptions: { axisLabel: { formatter: compact }, splitLine: { lineStyle: { color: '#e5e7eb', type: 'dashed' } } },
}))
const seriesStyle = computed(() => ({
  value: {
    label: props.label,
    color: '#0b5a94',
    echartOptions: props.kind === 'trend' ? {
      areaStyle: { color: 'rgba(11,90,148,0.14)' }, lineStyle: { width: 2 },
    } : { barMaxWidth: 24, itemStyle: { borderRadius: [0, 3, 3, 0] } },
  },
}))
</script>

<template>
  <div class="rep-native-chart w-full min-w-0" style="height: 270px">
    <AreaChart v-if="kind === 'trend'" :data="points" x="label" y="value" :x-axis="{ type: 'category' }" :y-axis="valueAxis"
      :series-config="seriesStyle" :show-data-points="true" :echart-options="{ animation: false }"/>
    <BarChart v-else :data="points" x="label" y="value" horizontal :x-axis="{ type: 'category' }" :y-axis="valueAxis"
      :series-config="seriesStyle" :echart-options="{ animation: false }"/>
  </div>
</template>
