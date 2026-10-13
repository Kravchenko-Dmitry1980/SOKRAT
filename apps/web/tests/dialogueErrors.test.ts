import { expect, test } from "vitest";
import { DialogueRequestError } from "../lib/api/dialogue";

test("medical-advice refusal tells the learner the question was not saved", () => {
  const error = new DialogueRequestError("PERSONAL_MEDICAL_ADVICE_BLOCKED");

  expect(error.message).toContain("не сохранён");
  expect(error.message).toContain("вымышленный учебный пример");
  expect(error.message).not.toContain("Вопрос сохранён");
});

test("service errors do not claim an unknown submission was saved", () => {
  const error = new DialogueRequestError("SERVICE_UNAVAILABLE");

  expect(error.message).not.toContain("Вопрос сохранён");
  expect(error.message).toContain("историю");
});
