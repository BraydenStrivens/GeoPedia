/**
 * Feature quiz for learning Kazakhstan's telephone area codes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { KAZAKHSTAN_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Kazakhstan's ${KAZAKHSTAN_AREA_CODE_QUESTIONS.length} telephone area codes. ` +
  `Numbers have 10 digits after the trunk 8 or +7, starting with the 3-digit area code: ` +
  `8 (7172) 12-34-56 in Astana is area code 717. Numbers starting with 70, 74 or 77 are mobile. ` +
  `The zones follow region borders. Shymkent shares 725 with Turkistan Region and Almaty shares 727 with Almaty Region. ` +
  `Ulytau Region was given 710 in 2022, but on Street View it mostly still shows Karagandy's 721, so it accepts both.`;

export const kazakhstanAreaCodesQuiz: FeatureQuiz = {
  id: "kazakhstan-area-codes",
  name: "Area Codes (Full)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "kazakhstan-area-codes",

  answerProperty: "area_codes",
  answerType: "multiple",

  grouping: {
    properties: [
      {
        property: "prefix2",
        label: "2-Digit Prefix",
        valueType: "string-array",
      },
    ],
  },

  questions: KAZAKHSTAN_AREA_CODE_QUESTIONS,
};
