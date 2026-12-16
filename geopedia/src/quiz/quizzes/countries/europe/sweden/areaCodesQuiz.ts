/**
 * Feature quiz for learning Sweden's telephone area codes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SWEDEN_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Sweden's ${SWEDEN_AREA_CODE_QUESTIONS.length} telephone area codes (riktnummer). ` +
  `Area codes are 2 to 4 digits long including the leading 0, e.g. 08 for Stockholm, 031 for Göteborg and 0910 for Skellefteå. ` +
  `Numbers beginning with 07 are mobile, and 010, 020 and 0900 numbers are not tied to a place. ` +
  `The zones are approximated from OpenStreetMap telephone numbers and follow district (parish) borders, so boundaries between rural codes are approximate.`;

export const swedenAreaCodesQuiz: FeatureQuiz = {
  id: "sweden-area-codes",
  name: "Riktnummer - Area Codes (Full)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "sweden-area-codes",

  answerProperty: "code",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "prefix2",
        label: "2-Digit Prefix",
        valueType: "string",
      },
      {
        property: "prefix3",
        label: "3-Digit Prefix",
        valueType: "string",
      },
    ],
  },

  questions: SWEDEN_AREA_CODE_QUESTIONS,
};
