/**
 * Feature quiz for learning Russia's telephone area codes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { RUSSIA_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Russia's ${RUSSIA_AREA_CODE_QUESTIONS.length} telephone area codes. ` +
  `Russian numbers have 10 digits after the trunk 8 or +7: a 3-digit area code and a 7-digit number, e.g. 8 (343) 123-45-67 in Yekaterinburg. ` +
  `Many towns write a longer local code such as (3452) for Tyumen, which still starts with the area code 345. ` +
  `Numbers starting with 9 are mobile and 800 is toll-free. ` +
  `The zones are approximated from OpenStreetMap telephone numbers and follow district borders. Crimea is not included.`;

export const russiaAreaCodesQuiz: FeatureQuiz = {
  id: "russia-area-codes",
  name: "Area Codes (Full)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "russia-area-codes",

  answerProperty: "area_codes",
  answerType: "multiple",

  grouping: {
    properties: [
      {
        property: "prefix1",
        label: "1-Digit Prefix",
        valueType: "string",
      },
      {
        property: "prefix2",
        label: "2-Digit Prefix",
        valueType: "string",
      },
    ],
  },

  questions: RUSSIA_AREA_CODE_QUESTIONS,
};
