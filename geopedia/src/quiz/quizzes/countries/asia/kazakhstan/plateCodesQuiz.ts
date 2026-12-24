/**
 * Feature quiz for learning Kazakhstan's licence plate region codes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { KAZAKHSTAN_PLATE_CODE_QUESTIONS } from "./data/plateCodes";

const description =
  `Learn Kazakhstan's ${KAZAKHSTAN_PLATE_CODE_QUESTIONS.length} licence plate region codes. ` +
  `The 2-digit code is printed at the right end of the plate, next to the flag, e.g. 123 ABC 01 for Astana. ` +
  `Each region and each of the cities of Astana, Almaty and Shymkent has its own code. `;

export const kazakhstanPlateCodesQuiz: FeatureQuiz = {
  id: "kazakhstan-plate-codes",
  name: "Licence Plate Codes",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "kazakhstan-regions",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: KAZAKHSTAN_PLATE_CODE_QUESTIONS,
};
