/**
 * Feature quiz for learning Finland's telephone area codes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { FINLAND_AREA_CODE_QUESTIONS } from "./data/areaCodes";

const description =
  `Learn Finland's ${FINLAND_AREA_CODE_QUESTIONS.length} telephone area codes (suuntanumerot). ` +
  `Area codes are 2 or 3 digits long including the leading 0, e.g. 09 for Helsinki, 02 for Turku and Pori and 016 for Lapland. ` +
  `Numbers beginning with 04 or 050 are mobile, and 010, 020, 029, 030 and 0800 numbers are not tied to a place. ` +
  `The zones are approximated from OpenStreetMap telephone numbers and follow municipal borders.`;

export const finlandAreaCodesQuiz: FeatureQuiz = {
  id: "finland-area-codes",
  name: "Suuntanumerot - Area Codes (Full)",
  description,

  quizTopic: "Area Codes",
  kind: "feature",
  mapId: "finland-area-codes",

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

  questions: FINLAND_AREA_CODE_QUESTIONS,
};
