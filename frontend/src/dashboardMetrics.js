export const dashboardMetrics = {
  sales: { title: 'Sales', route: 'DashboardSales', label: 'Net sales', basis: 'Month to date vs the equivalent dates last month' },
  expenses: { title: 'Expenses', route: 'DashboardExpenses', lowerIsBetter: true, label: 'Net expenses', basis: 'Month to date vs the equivalent dates last month' },
  credit: { title: 'Market Credit', route: 'DashboardCredit', lowerIsBetter: true, label: 'Outstanding', basis: 'Current balance vs the prior month-end comparison' },
  overdue: { title: 'Overdue invoices', route: 'DashboardOverdue', lowerIsBetter: true, label: 'Overdue invoices', basis: 'Current invoice count vs the prior month-end comparison' },
}

export function growthLabel(value) {
  if (value === null || value === undefined || value === '') return ''
  const number = Number(value)
  if (!Number.isFinite(number)) return ''
  return new Intl.NumberFormat(undefined, { style: 'percent', maximumFractionDigits: 1, signDisplay: 'exceptZero' }).format(number / 100)
}
