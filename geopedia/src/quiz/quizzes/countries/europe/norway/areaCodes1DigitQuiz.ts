/**
 * Feature quiz for learning Norway's 1-digit telephone area code zones.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { NORWAY_AREA_CODE_1_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Norway's ${NORWAY_AREA_CODE_1_DIGIT_QUESTIONS.length} major telephone number zones. ` +
  `Norwegian landline numbers have 8 digits and begin with 2, 3, 5, 6 or 7 depending on the region. ` +
  `Numbers beginning with 4 or 9 are mobile and 8 is used for special services. ` +
  `The boundaries are approximated using telephone observations from OpenStreetMap.`;

export const norwayAreaCodes1DigitQuiz: FeatureQuiz = {
  id: "norway-area-codes-1-digit",
  name: "Retningsnummer - Area Codes (1 Digit)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "norway-area-codes-1-digit",

  answerProperty: "code",
  answerType: "single",

  questions: NORWAY_AREA_CODE_1_DIGIT_QUESTIONS,
};
