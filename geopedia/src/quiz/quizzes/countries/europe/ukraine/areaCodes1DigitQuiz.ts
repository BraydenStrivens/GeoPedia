/**
 * Feature quiz for learning Ukraine's 1-digit telephone area code prefixes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { UKRAINE_AREA_CODE_1_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Ukraine's ${UKRAINE_AREA_CODE_1_DIGIT_QUESTIONS.length} telephone area code zones by their first digit. ` +
  `Within Ukraine numbers are dialled with a leading 0 (0XX), or +380 from abroad. ` +
  `Numbers starting with 50, 63, 66, 67, 68, 73 or 91-99 are mobile.`;

export const ukraineAreaCodes1DigitQuiz: FeatureQuiz = {
  id: "ukraine-area-codes-1-digit",
  name: "Area Codes (1 Digit)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "ukraine-area-codes-1-digit",

  answerProperty: "code",
  answerType: "single",

  questions: UKRAINE_AREA_CODE_1_DIGIT_QUESTIONS,
};
