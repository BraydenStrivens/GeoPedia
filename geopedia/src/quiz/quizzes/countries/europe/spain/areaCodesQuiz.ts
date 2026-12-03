/**
 * Quiz for Spain's geographic telephone area codes.
 *
 * Includes two-digit and three-digit area codes beginning with 9.
 * Supports grouping by two-digit area code prefix.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SPAIN_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${SPAIN_AREA_CODE_QUESTIONS.length} geographic area codes of Spain beginning with 9. ` +
  `Spanish phone numbers are 9 digits long, with geographic landline codes beginning with 9 and non-geographic mobile numbers beginning with 6 or 7. ` +
  `Geographic area codes are 2 or 3 digits long.`;

export const spainAreaCodesQuiz: FeatureQuiz = {
  id: "spain-area-codes",
  name: "Full Area Codes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "spain-area-codes",

  answerProperty: "area_code",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "prefix",
        label: "Prefix",
        valueType: "string",
      },
    ],
  },

  questions: SPAIN_AREA_CODE_QUESTIONS,
};
