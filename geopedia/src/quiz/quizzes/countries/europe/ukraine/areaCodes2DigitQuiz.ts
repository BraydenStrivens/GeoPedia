/**
 * Feature quiz for learning Ukraine's 2-digit telephone area codes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { UKRAINE_AREA_CODE_2_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Ukraine's ${UKRAINE_AREA_CODE_2_DIGIT_QUESTIONS.length} telephone area codes (телефонні коди). ` +
  `Within Ukraine numbers are dialled with a leading 0 (044). ` +
  `A third digit of 2 usually marks the oblast capital (0322 Lviv). ` +
  `Numbers starting with 50, 63, 66, 67, 68, 73 or 91-99 are mobile.`;

export const ukraineAreaCodes2DigitQuiz: FeatureQuiz = {
  id: "ukraine-area-codes-2-digit",
  name: "Area Codes (2 Digits)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "ukraine-area-codes-2-digit",

  answerProperty: "code",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "prefix1",
        label: "1-Digit Prefix",
        valueType: "string",
      },
    ],
  },

  questions: UKRAINE_AREA_CODE_2_DIGIT_QUESTIONS,
};
