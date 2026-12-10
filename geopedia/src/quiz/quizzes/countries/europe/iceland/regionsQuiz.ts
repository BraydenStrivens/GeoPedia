/**
 * Feature quiz for Iceland's statistical regions.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { ICELAND_REGION_QUESTIONS } from "./data/admin";

const description = `Learn Iceland's ${ICELAND_REGION_QUESTIONS.length} statistical regions (landsvæði) `;

export const icelandRegionsQuiz: FeatureQuiz = {
  id: "iceland-regions",
  name: "Landsvæði (Regions)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "iceland-regions",

  answerProperty: "admin_id",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: ICELAND_REGION_QUESTIONS,
};
