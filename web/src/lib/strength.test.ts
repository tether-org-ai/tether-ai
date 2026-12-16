import { describe, expect, it } from "vitest";

import { passwordStrength } from "./strength";

describe("passwordStrength", () => {
  it("says empty, then too short under 12 characters", () => {
    expect(passwordStrength("")).toEqual({ score: 0, label: "Empty" });
    expect(passwordStrength("Abcdef1!xyz")).toEqual({ score: 0, label: "Too short" });
  });

  it("refuses a password that contains the username", () => {
    expect(passwordStrength("yasser is my passphrase", "Yasser")).toEqual({ score: 0, label: "Contains the username" });
    expect(passwordStrength("ab is fine and long enough", "ab").score).toBeGreaterThan(0);
  });

  it("calls a repeated pattern too simple", () => {
    expect(passwordStrength("aaaaaaaabbbbbbbb")).toEqual({ score: 1, label: "Too simple" });
  });

  it("rewards length and several unrelated words", () => {
    expect(passwordStrength("correcthorse")).toEqual({ score: 2, label: "Fair" });
    expect(passwordStrength("Correct1Horse")).toEqual({ score: 3, label: "Good" });
    expect(passwordStrength("correct horse battery staple").score).toBe(4);
    expect(passwordStrength("abcdefghijklmnopqrstuvwxyz").label).toBe("Strong");
  });
});
