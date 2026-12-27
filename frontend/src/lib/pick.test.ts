import { describe, expect, it } from "vitest";
import { pickAmount, pickDate, pickMerchant, pickValue } from "./pick";
import { targetScale } from "./image";

describe("words tapped on the bill", () => {
  it("reads amounts with Indian grouping and symbols", () => {
    expect(pickAmount("₹1,23,456.50")).toBe("123456.50");
    expect(pickAmount("Rs. 40")).toBe("40.00");
    expect(pickAmount("0.00")).toBeNull();
    expect(pickAmount("Total")).toBeNull();
  });
  it("reads dates day first and refuses impossible ones", () => {
    expect(pickDate("05/11/26")).toBe("2026-11-05");
    expect(pickDate("Date: 5-11-2026 19:22")).toBe("2026-11-05");
    expect(pickDate("05 Nov 2026")).toBe("2026-11-05");
    expect(pickDate("2026-11-05")).toBe("2026-11-05");
    expect(pickDate("31/02/2026")).toBeNull();
    expect(pickDate("12.50")).toBeNull();
  });
  it("tidies shop names and refuses numbers", () => {
    expect(pickMerchant("** SHREE BALAJI STORES,")).toBe("Shree Balaji Stores");
    expect(pickMerchant("iD Fresh")).toBe("iD Fresh");
    expect(pickValue("merchant", "294.00")).toBeNull();
  });
});

describe("photo size before upload", () => {
  it("limits big photos, keeps small ones and long narrow bills readable", () => {
    expect(targetScale(4000, 3000)).toBe(0.5);
    expect(targetScale(1500, 900)).toBe(1);
    expect(targetScale(8000, 2000)).toBe(0.5); // short side stays at 1000 px
  });
});
