/**
 * Add thousands separators: "1726989.33" becomes "1,726,989.33".
 *
 * This only edits the text. Converting to a number could change the amount.
 */
export function formatAmount(amount: string): string {
  const [whole, ...decimals] = amount.split('.')
  return [whole.replace(/\B(?=(\d{3})+$)/g, ','), ...decimals].join('.')
}

export function formatMoney(amount: string, currency: string): string {
  return `${formatAmount(amount)} ${currency}`
}

/** Quantities arrive with three decimals: "3.000" becomes "3", and "1.500" becomes "1.5". */
export function formatQuantity(quantity: string): string {
  return formatAmount(quantity.replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, ''))
}
