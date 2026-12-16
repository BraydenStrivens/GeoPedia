/**
 * Feature quiz for learning Sweden's 3-digit telephone area code prefixes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SWEDEN_AREA_CODE_3_DIGIT_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Sweden's ${SWEDEN_AREA_CODE_3_DIGIT_QUESTIONS.length} telephone area code zones by their first three digits, including the leading 0. ` +
  `For example, 091 covers Skellefteå (0910), Piteå (0911) and the surrounding codes, while short codes such as 031 Göteborg are their own zone and 08 Stockholm keeps its 2 digits. ` +
  `Numbers beginning with 07 are mobile and do not indicate a location. ` +
  `The zones are approximated from OpenStreetMap telephone numbers.`;

export const swedenAreaCodes3DigitQuiz: FeatureQuiz = {
  id: "sweden-area-codes-3-digit",
  name: "Riktnummer - Area Codes (3 Digits)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "sweden-area-codes-3-digit",

  answerProperty: "code",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "prefix2",
        label: "2-Digit Prefix",
        valueType: "string",
      },
    ],
  },

  questions: SWEDEN_AREA_CODE_3_DIGIT_QUESTIONS,
};
