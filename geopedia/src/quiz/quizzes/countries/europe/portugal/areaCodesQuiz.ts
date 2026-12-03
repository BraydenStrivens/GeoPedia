/**
 * Phone code quiz for Portugal's detailed geographic phone codes.
 *
 * Supports multiple-answer regions and grouping by two-digit prefix.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { PORTUGAL_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${PORTUGAL_AREA_CODE_QUESTIONS.length} geographic phone codes of Portugal. ` +
  `Phone numbers are 9 digits long, with landlines starting with 2 and mobile numbers starting with 9. ` +
  `Area codes are 3 digits long, except for Lisboa (21) and Porto (22).`;

export const portugalAreaCodesQuiz: FeatureQuiz = {
  id: "portugal-area-codes",
  name: "3-Digit Phone Codes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "portugal-area-codes",

  answerProperty: "area_codes",
  answerType: "multiple",

  grouping: {
    properties: [
      {
        property: "prefix",
        label: "Prefix",
        valueType: "string",
      },
    ],
  },

  questions: PORTUGAL_AREA_CODE_QUESTIONS,
};
