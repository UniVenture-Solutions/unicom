<script setup>
import { Button, FeatherIcon } from 'frappe-ui'
import { RouterLink } from 'vue-router'
import MetricGrowth from './MetricGrowth.vue'
defineProps({ title: String, metric: Object, error: String, formatAmount: Function, routeName: String, basis: String, lowerIsBetter: Boolean })
defineEmits(['retry'])
</script>

<template>
  <section class="relative flex min-w-0 flex-col rounded-lg border border-gray-200 bg-white p-5 hover:border-gray-400 sm:p-6">
    <h2 class="text-base font-medium">
      <RouterLink :to="{ name: routeName }" class="flex items-start justify-between gap-2 rounded hover:underline after:absolute after:inset-0 after:rounded-lg focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-blue-600">
        <span>{{ title }}</span><FeatherIcon name="arrow-up-right" class="mt-0.5 h-4 w-4 shrink-0 text-gray-500" aria-hidden="true"/>
      </RouterLink>
    </h2>
    <p v-if="!metric && !error" role="status" class="mt-3 text-sm text-gray-500">Loading…</p>
    <p v-else-if="error" role="alert" class="mt-3 text-sm text-gray-600">{{ error }} <Button size="sm" variant="ghost" class="relative z-10" @click="$emit('retry')">Retry</Button></p>
    <p v-else-if="!metric.available" class="mt-3 text-sm text-gray-500">{{ metric.unavailableText || 'Unavailable with your current accounting access.' }}</p>
    <p v-else-if="!metric.items.length" class="mt-3 text-sm text-gray-500">{{ metric.emptyText || 'No matching entries.' }}</p>
    <ul v-else class="mt-3 flex flex-1 flex-col gap-3">
      <li v-for="item in metric.items" :key="item.company || item.currency || 'total'" class="flex min-w-0 flex-1 flex-col gap-2" :title="item.company">
        <p v-if="metric.items.length > 1 && item.company" class="text-xs text-gray-500">{{ item.company }}</p>
        <div v-if="item.available !== false" class="mt-1 flex flex-wrap items-baseline gap-2">
          <span v-if="item.currency" class="text-sm text-gray-600">{{ item.currency }}</span>
          <span class="break-all text-2xl font-semibold tabular-nums">{{ formatAmount(item.amount) }}</span>
        </div>
        <p v-else class="mt-1 text-sm text-gray-500" title="Required data, category or read access is unavailable.">Unavailable</p>
        <MetricGrowth v-if="item.available !== false" class="mt-auto self-end" :value="item.change_pct" :basis="basis" :lower-is-better="lowerIsBetter"/>
      </li>
    </ul>
    <p v-if="metric?.omittedCurrencyCount" class="mt-2 text-xs text-gray-600">{{ metric.omittedCurrencyCount }} invoices omitted because their account currency is missing.</p>
  </section>
</template>
