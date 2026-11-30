<script setup>
import { computed } from 'vue'
import { FeatherIcon } from 'frappe-ui'
import { growthLabel } from './dashboardMetrics'
const props = defineProps({ value: [Number, String], basis: String, lowerIsBetter: Boolean })
const label = computed(() => growthLabel(props.value))
const direction = computed(() => Math.sign(Number(props.value)))
const favorable = computed(() => props.lowerIsBetter ? direction.value < 0 : direction.value > 0)
</script>

<template>
  <span v-if="label" class="inline-flex items-center gap-1 text-xs font-medium tabular-nums text-gray-700" :title="basis">
    <FeatherIcon v-if="direction" :name="direction > 0 ? 'arrow-up' : 'arrow-down'"
      class="h-3.5 w-3.5" :class="favorable ? 'text-green-700' : 'text-red-700'" aria-hidden="true"/>
    {{ label }}<span class="sr-only">. {{ direction ? (favorable ? 'Favorable change. ' : 'Unfavorable change. ') : '' }}{{ basis }}</span>
  </span>
</template>
