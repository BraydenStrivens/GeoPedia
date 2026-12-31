/**
 * Feature quiz for learning Ukraine's licence plate region codes.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { UKRAINE_PLATE_CODE_QUESTIONS } from "./data/plateCodes";

const description =
  `Learn Ukraine's ${UKRAINE_PLATE_CODE_QUESTIONS.length} licence plate region codes. ` +
  `Each oblast, Kyiv and Sevastopol has its own 2-letter code (AA for Kyiv, AI for Kyiv Oblast). ` +
  `These codes are found at the start of the newer plates, which have the blue and yellow flag on the left side, ` +
  `e.g. AA 1234 BC. The older plates use a number code for the region instead, similar to Russia's.`;

export const ukrainePlateCodesQuiz: FeatureQuiz = {
  id: "ukraine-plate-codes",
  name: "Licence Plate Codes",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "ukraine-oblasts",

  answerProperty: "plate_code",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: UKRAINE_PLATE_CODE_QUESTIONS,
};
