/**
 * Feature quiz for learning Russia's 1-digit telephone area code prefixes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { RUSSIA_AREA_CODE_1_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Russia's ${RUSSIA_AREA_CODE_1_DIGIT_QUESTIONS.length} telephone area code zones by their first digit. ` +
  `Numbers starting with 9 are mobile. Crimea is not included.`;

export const russiaAreaCodes1DigitQuiz: FeatureQuiz = {
  id: "russia-area-codes-1-digit",
  name: "Area Codes (1 Digit)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "russia-area-codes-1-digit",

  answerProperty: "code",
  answerType: "single",

  questions: RUSSIA_AREA_CODE_1_DIGIT_QUESTIONS,
};
