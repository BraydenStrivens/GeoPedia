/**
 * Feature quiz for learning Norway's telephone area codes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { NORWAY_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Norway's ${NORWAY_AREA_CODE_QUESTIONS.length} regional telephone number prefixes. ` +
  `Norwegian numbers have 8 digits and no area code is dialled, but the first two digits ` +
  `of a landline number still show the region it was issued in (e.g. +47 55 12 34 56 in Bergen). ` +
  `Oslo uses the whole 2 series (21–24), so it is a single zone. ` +
  `Numbers beginning with 4 or 9 are mobile and 8 is used for special services. ` +
  `The boundaries are approximated using telephone observations from OpenStreetMap.`;

export const norwayAreaCodesQuiz: FeatureQuiz = {
  id: "norway-area-codes",
  name: "Retningsnummer - Area Codes (2 Digits)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "norway-area-codes",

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

  questions: NORWAY_AREA_CODE_QUESTIONS,
};
