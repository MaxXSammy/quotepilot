/** Display only. All amounts are calculated by the backend and arrive as decimal strings. */
const amountFormat = new Intl.NumberFormat("de-DE", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const priceFormat = new Intl.NumberFormat("de-DE", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
});
const countFormat = new Intl.NumberFormat("de-DE");

export const amount = (value: string) => amountFormat.format(Number(value));
export const price = (value: string) => priceFormat.format(Number(value));
export const count = (value: number) => countFormat.format(value);
export const day = (value: string) => value.split("-").reverse().join(".");
