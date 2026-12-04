/**
 * Quiz for France's detailed geographic telephone area codes.
 *
 * Supports grouping by the five geographic telephone zones.
 * Gironde accepts two area codes, while Île-de-France uses
 * its shorter 01 prefix.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { FRANCE_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${FRANCE_AREA_CODE_QUESTIONS.length} detailed geographic telephone area code prefixes of France. ` +
  `French phone numbers contain 10 digits domestically (0X XX XX XX XX).` +
  `The third and fourth digits of geographic landline numbers historically identify smaller regions or cities. ` +
  `Mobile (06-07) and VoIP (09) numbers are non-geographic. `;

export const franceAreaCodesQuiz: FeatureQuiz = {
  id: "france-area-codes",
  name: "3-Digit Area Code Prefixes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "france-area-codes",

  answerProperty: "area_codes",
  answerType: "multiple",

  grouping: {
    properties: [
      {
        property: "prefix",
        label: "1-Digit Prefix",
        valueType: "string",
      },
    ],
  },

  questions: FRANCE_AREA_CODE_QUESTIONS,
};
