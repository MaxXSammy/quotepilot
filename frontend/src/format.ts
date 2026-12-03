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
const momentFormat = new Intl.DateTimeFormat("de-DE", { dateStyle: "short", timeStyle: "short" });
/** A point in time in the reader's own time zone. */
export const moment = (value: string) => momentFormat.format(new Date(value));

const WORDS: Record<string, Record<string, string>> = {
  freight_term: { amount: "Frachtbetrag", free_house: "frei Haus" },
  iso9001: { true: "ja", false: "nein" },
};

/** A stored value as it is shown. Numbers keep every digit, only the decimal sign changes. */
export function fieldValue(key: string, value: string | null) {
  if (value === null) return "offen";
  return WORDS[key]?.[value] ?? value.replace(".", ",");
}

/** A stored value as the start of a German input field. */
export function germanInput(key: string, value: string | null) {
  if (value === null) return "";
  return key in WORDS ? value : value.replace(".", ",");
}
