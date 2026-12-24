/**
 * Feature quiz for learning Kazakhstan's 2-digit area code prefixes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { KAZAKHSTAN_AREA_CODE_2_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Kazakhstan's ${KAZAKHSTAN_AREA_CODE_2_DIGIT_QUESTIONS.length} area code prefixes. ` +
  `Area codes are the first 3 digits after the trunk 8 or +7, e.g. 8 (7172) in Astana starts with 71. `;

export const kazakhstanAreaCodes2DigitQuiz: FeatureQuiz = {
  id: "kazakhstan-area-codes-2-digit",
  name: "Area Codes (2 Digits)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "kazakhstan-area-codes-2-digit",

  answerProperty: "prefixes",
  answerType: "multiple",

  questions: KAZAKHSTAN_AREA_CODE_2_DIGIT_QUESTIONS,
};
