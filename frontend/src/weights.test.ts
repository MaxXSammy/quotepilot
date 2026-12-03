import { describe, expect, it } from "vitest";
import type { Weights } from "./api/client";
import { rebalance } from "./weights";

const start: Weights = { price: 60, lead_time: 20, payment: 10, quality: 10 };
const total = (weights: Weights) => Object.values(weights).reduce((a, b) => a + b, 0);

describe("rebalance", () => {
  it("keeps the proportion of the other weights", () => {
    expect(rebalance(start, "price", 20)).toEqual({
      price: 20,
      lead_time: 40,
      payment: 20,
      quality: 20,
    });
  });

  it("always adds up to 100 in whole numbers", () => {
    for (let value = 0; value <= 100; value++) {
      const moved = rebalance(start, "lead_time", value);
      expect(total(moved)).toBe(100);
      expect(moved.lead_time).toBe(value);
      expect(Object.values(moved).every((w) => Number.isInteger(w) && w >= 0)).toBe(true);
    }
  });

  it("spreads the rest evenly if the others were all zero", () => {
    const moved = rebalance({ price: 100, lead_time: 0, payment: 0, quality: 0 }, "price", 90);
    expect(total(moved)).toBe(100);
    expect([moved.lead_time, moved.payment, moved.quality].sort()).toEqual([3, 3, 4]);
  });
});
