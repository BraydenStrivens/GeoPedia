/**
 * Telephone area code quiz for the Netherlands'
 * complete geographic area codes.
 *
 * Supports hierarchical grouping by one-digit
 * and two-digit prefixes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { NETHERLANDS_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${NETHERLANDS_AREA_CODE_QUESTIONS.length} geographic telephone area codes of the Netherlands. ` +
  `Landline numbers contain 10 digits, with a two- or three-digit area code following the leading 0. ` +
  `Mobile numbers begin with 06 and are not geographically assigned.`;

export const netherlandsAreaCodesQuiz: FeatureQuiz = {
  id: "netherlands-area-codes",
  name: "3-Digit Area Codes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "netherlands-area-codes",

  answerProperty: "area_code",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "prefix",
        label: "1-Digit Prefix",
        valueType: "string",
      },
      {
        property: "prefix_2_digit",
        label: "2-Digit Prefix",
        valueType: "string",
      },
    ],
  },

  questions: NETHERLANDS_AREA_CODE_QUESTIONS,
};
