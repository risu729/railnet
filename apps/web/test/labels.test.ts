import { expect, test } from "bun:test";
import { protectionLabels } from "../src/ui/labels.ts";

test("train protection labels", () => {
  expect(protectionLabels("atc:DS")).toEqual(["ATC（DS）"]);
  expect(protectionLabels("atc:DS;ats;atacs")).toEqual(["ATC（DS）", "ATS", "ATACS"]);
  expect(protectionLabels("ats:S1")).toEqual(["ATS（S1）"]);
});
