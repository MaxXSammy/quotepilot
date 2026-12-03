import type { Weights } from "./api/client";

/** Move one weight and let the others share the rest in their old proportion. Always 100. */
export function rebalance(weights: Weights, key: keyof Weights, value: number): Weights {
  const others = (Object.keys(weights) as (keyof Weights)[]).filter((other) => other !== key);
  const before = others.reduce((sum, other) => sum + weights[other], 0);
  const rest = 100 - value;
  const exact = others.map((other) => ({
    other,
    share: before ? (weights[other] * rest) / before : rest / others.length,
  }));
  const result = { ...weights, [key]: value };
  for (const { other, share } of exact) result[other] = Math.floor(share);
  // Whole numbers: hand out what rounding left over, largest fraction first.
  const left = 100 - Object.values(result).reduce((sum, weight) => sum + weight, 0);
  exact
    .sort((a, b) => (b.share % 1) - (a.share % 1))
    .slice(0, left)
    .forEach(({ other }) => (result[other] += 1));
  return result;
}
