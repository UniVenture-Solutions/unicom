const monthFormatter = new Intl.DateTimeFormat('en', {
  month: 'short', year: 'numeric', timeZone: 'UTC',
})

function closingContext(remarks, representative) {
  const identity = String(representative || '').trim().replace(/[^A-Za-z0-9-]+/g, '-').replace(/^-+|-+$/g, '')
  const identifier = remarks.match(/\bPRC-[A-Za-z0-9-]+-\d{4}-(?:0[1-9]|1[0-2])\b/i)?.[0]
  if (!identity || !identifier) return ''
  const prefix = `PRC-${identity}-`
  if (!identifier.toLowerCase().startsWith(prefix.toLowerCase())) return ''

  const supplier = identifier.slice(prefix.length, -8).replace(/-+/g, ' ')
  const month = monthFormatter.format(new Date(`${identifier.slice(-7)}-01T00:00:00Z`))
  return [supplier, month].filter(Boolean).join(' · ')
}

export function shortLedgerRemark(value, representative) {
  const text = String(value || '').trim().replace(/\s+/g, ' ')
  if (!text) return ''

  const closingTypes = [
    [/^Bonus Claim Settlement\b/i, 'Bonus settlement'],
    [/^PR Closing Discount Recovery\b/i, 'Closing discount recovery'],
    [/^Product Representative Closing\b/i, 'Monthly closing'],
  ]
  const closing = closingTypes.find(([pattern]) => pattern.test(text))
  if (closing) {
    const context = closingContext(text, representative)
    return context ? `${closing[1]} · ${context}` : closing[1]
  }

  const lines = String(value).trim().split(/\r?\n/).map(line => line.trim()).filter(Boolean)
  const invoices = lines.map(line => line.match(/^(?:[^a-z]*[\d.,]+\s+)?against Sales Invoice\s+([\w-]+)\.?$/i)?.[1])
  if (invoices.every(Boolean)) {
    const references = [...new Set(invoices)]
    return references.length === 1 ? `Applied to invoice ${references[0]}` : `Applied to ${references.length} invoices`
  }

  if (text.length <= 96) return text
  const first = text.slice(0, 96).replace(/\s+\S*$/, '')
  return `${first || text.slice(0, 96)}…`
}
