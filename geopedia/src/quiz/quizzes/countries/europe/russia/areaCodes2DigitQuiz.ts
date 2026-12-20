/**
 * Feature quiz for learning Russia's 2-digit telephone area code prefixes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { RUSSIA_AREA_CODE_2_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Russia's ${RUSSIA_AREA_CODE_2_DIGIT_QUESTIONS.length} telephone area code prefixes by their first two digits. ` +
  `Numbers starting with 9 are mobile and 800 is toll-free. ` +
  `The zones are approximated from OpenStreetMap telephone numbers. Crimea is not included.`;

export const russiaAreaCodes2DigitQuiz: FeatureQuiz = {
  id: "russia-area-codes-2-digit",
  name: "Area Codes (2 Digits)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "russia-area-codes-2-digit",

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

  questions: RUSSIA_AREA_CODE_2_DIGIT_QUESTIONS,
};
