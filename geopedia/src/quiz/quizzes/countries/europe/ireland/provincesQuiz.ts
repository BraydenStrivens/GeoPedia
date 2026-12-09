/**
 * Feature quiz for the traditional provinces of Ireland.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { IRELAND_PROVINCE_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${IRELAND_PROVINCE_QUESTIONS.length} traditional provinces of Ireland. ` +
  `The provinces are historical divisions rather than modern administrative regions. `;

export const irelandProvincesQuiz: FeatureQuiz = {
  id: "ireland-provinces",
  name: "Provinces",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "ireland-provinces",

  answerProperty: "admin_id",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: IRELAND_PROVINCE_QUESTIONS,
};
