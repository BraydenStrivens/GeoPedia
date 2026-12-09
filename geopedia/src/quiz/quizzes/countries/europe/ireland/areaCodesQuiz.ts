/**
 * Feature quiz for Ireland's geographic telephone area codes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { IRELAND_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn the ${IRELAND_AREA_CODE_QUESTIONS.length} geographic telephone area codes of Ireland. ` +
  `Geographic area codes contain two to four digits, including the leading 0, while mobile numbers ` +
  `generally begin with 08. The boundaries are approximated using ` +
  `telephone observations from OpenStreetMap.`;

export const irelandAreaCodesQuiz: FeatureQuiz = {
  id: "ireland-area-codes",
  name: "Area Codes",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "ireland-area-codes",

  answerProperty: "area_code",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "prefix",
        label: "Area Code Prefix",
        valueType: "string",
      },
    ],
  },

  questions: IRELAND_AREA_CODE_QUESTIONS,
};
