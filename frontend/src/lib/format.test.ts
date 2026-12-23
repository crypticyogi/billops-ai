import { expect, test } from 'vitest'
import { formatMoney, formatQuantity } from './format.ts'

test('adds separators without changing any digit', () => {
  expect(formatMoney('1726989.33', 'EUR')).toBe('1,726,989.33 EUR')
  expect(formatMoney('0.00', 'EUR')).toBe('0.00 EUR')
  expect(formatMoney('999.90', 'USD')).toBe('999.90 USD')
  expect(formatMoney('-123456.70', 'CHF')).toBe('-123,456.70 CHF')
  // A JavaScript number would turn this into ...992.
  expect(formatMoney('9007199254740993.01', 'EUR')).toBe('9,007,199,254,740,993.01 EUR')
})

test('shortens quantities', () => {
  expect(formatQuantity('3.000')).toBe('3')
  expect(formatQuantity('1.500')).toBe('1.5')
  expect(formatQuantity('1200.000')).toBe('1,200')
})
