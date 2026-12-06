import { describe, expect, it } from "vitest";
import { filtersToSearch, hrefWithFilters, pickFilters, validateFilters } from "./filters";

describe("filters", () => {
  it("validates date order and span", () => {
    expect(validateFilters({ date_from: "2026-12-06", date_to: "2026-12-01" })).toMatch(/sebelum/);
    expect(validateFilters({ date_from: "2026-01-01", date_to: "2026-12-06" })).toMatch(/120/);
    expect(validateFilters({ date_from: "2026-11-07", date_to: "2026-12-06" })).toBeNull();
  });
  it("picks only known filter keys", () => {
    expect(pickFilters(new URLSearchParams("region=Jawa&page=2&x=1"))).toEqual({ region: "Jawa" });
  });
  it("serialises filters", () => {
    expect(filtersToSearch({ region: "Jawa", category: "dairy" })).toBe("?region=Jawa&category=dairy");
    expect(filtersToSearch({})).toBe("");
  });
  it("carries filters into drilldown links without overriding explicit params", () => {
    expect(hrefWithFilters("/logistics?late_only=true", { region: "Jawa" })).toBe(
      "/logistics?late_only=true&region=Jawa",
    );
    expect(hrefWithFilters("/inventory?region=Sumatra", { region: "Jawa" })).toBe("/inventory?region=Sumatra");
  });
});
