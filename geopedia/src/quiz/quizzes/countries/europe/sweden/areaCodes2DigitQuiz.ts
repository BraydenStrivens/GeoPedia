/**
 * Feature quiz for learning Sweden's 2-digit telephone area code zones.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SWEDEN_AREA_CODE_2_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Sweden's ${SWEDEN_AREA_CODE_2_DIGIT_QUESTIONS.length} major telephone area code zones by their first two digits, including the leading 0. ` +
  `Landline area codes begin with 01 to 06, 08 (Stockholm) or 09 (Norrland). ` +
  `Numbers beginning with 07 are mobile and do not indicate a location. ` +
  `The zones are approximated from OpenStreetMap telephone numbers.`;

export const swedenAreaCodes2DigitQuiz: FeatureQuiz = {
  id: "sweden-area-codes-2-digit",
  name: "Riktnummer - Area Codes (2 Digits)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "sweden-area-codes-2-digit",

  answerProperty: "code",
  answerType: "single",

  questions: SWEDEN_AREA_CODE_2_DIGIT_QUESTIONS,
};
