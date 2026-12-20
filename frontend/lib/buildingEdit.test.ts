import { describe, expect, it } from "vitest";
import { applyCells, cleanSections, isNameless } from "./buildingEdit";

describe("cleanSections", () => {
  it("bo'sh qator va nomsiz bo'sh bo'limni tashlaydi, qiymatsiz maydonni qoldiradi", () => {
    expect(
      cleanSections([
        {
          title: " Bino ",
          rows: [
            [" Lift ", " yo'q "],
            ["Izoh", ""],
            ["", "  "],
          ],
        },
        { title: "", rows: [["", ""]] },
        { title: "Jihozlar", rows: [] },
      ]),
    ).toEqual([
      {
        title: "Bino",
        rows: [
          ["Lift", "yo'q"],
          ["Izoh", ""],
        ],
      },
      { title: "Jihozlar", rows: [] },
    ]);
  });
});

describe("isNameless", () => {
  it("faqat qiymati bor, nomi yo'q qator", () => {
    expect(isNameless(" ", "5 ta")).toBe(true);
    expect(isNameless("", "")).toBe(false);
    expect(isNameless("Lift", "")).toBe(false);
  });
});

describe("applyCells", () => {
  const base = {
    "7.1": { maydon: 443.6 },
    "3.1": { son: 1961 },
    "99": { eski: "qoladi" },
  };

  it("son sifatida saqlaydi, bo'shatilgan katakni olib tashlaydi, ko'rinmaganiga tegmaydi", () => {
    const { values, errors } = applyCells(base, [
      { row: "7.1", col: "maydon", type: "decimal", raw: "1 250,5" },
      { row: "3.1", col: "son", type: "int", raw: "" },
      { row: "4", col: "qaror", type: "longtext", raw: " Yangi bino " },
      { row: "5", col: "moslashgan", type: "enum", raw: "Moslashgan" },
    ]);
    expect(errors).toEqual({});
    expect(values).toEqual({
      "7.1": { maydon: 1250.5 },
      "4": { qaror: "Yangi bino" },
      "5": { moslashgan: "Moslashgan" },
      "99": { eski: "qoladi" },
    });
    expect(base["3.1"]).toEqual({ son: 1961 }); // kirish o'zgarmaydi
  });

  it("sonli katakdagi matn — xato, qiymat o'zgarmaydi", () => {
    const { values, errors } = applyCells(base, [
      { row: "7.1", col: "maydon", type: "decimal", raw: "katta" },
    ]);
    expect(errors).toEqual({ "7.1/maydon": "Son kiritilishi kerak" });
    expect(values["7.1"]).toEqual({ maydon: 443.6 });
  });
});
